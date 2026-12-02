"""video-to-text <url>: print what a video says, with timestamps.

The words come from the video's own captions when it has them, in the language of the video. When it has
none, the audio is downloaded and transcribed on this computer. Nothing is translated.
"""
import glob
import json
import os
import re
import site
import sys
import tempfile
from pathlib import Path

import yt_dlp


class Silent:  # yt-dlp's log stays out of the output; a failure becomes one line
    def debug(self, message): pass
    def warning(self, message): pass
    def error(self, message): pass


QUIET = {"quiet": True, "no_warnings": True, "noplaylist": True, "color": "no_color", "logger": Silent()}
READABLE = ("json3", "vtt", "srt")


def clean(text):
    """A caption's text without its inline timing and style tags."""
    return " ".join(re.sub(r"<[^>]+>", "", text).split())


def parse_json3(data):
    """YouTube json3 captions -> [(start_seconds, text)]."""
    cues = []
    for event in data.get("events", []):
        text = clean("".join(seg.get("utf8", "") for seg in event.get("segs") or []))
        if text:
            cues.append((event.get("tStartMs", 0) / 1000, text))
    return cues


def parse_vtt(text):
    """WebVTT or SRT captions -> [(start_seconds, text)], without the repeats of rolling captions."""
    cues, start, last = [], 0.0, None
    stamp = re.compile(r"(?:(\d+):)?(\d{2}):(\d{2})[.,](\d{3})\s+-->")
    for line in map(str.strip, text.splitlines()):
        match = stamp.match(line)
        if match:
            h, m, s, ms = (int(g or 0) for g in match.groups())
            start = h * 3600 + m * 60 + s + ms / 1000
        elif line and not line.isdigit() and not line.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")):
            line = clean(line)
            if line and line != last:
                cues.append((start, line))
                last = line
    return cues


def pick_track(info):
    """(kind, language, format) of the captions in the video's own language, human before automatic."""
    own = info.get("language")
    for kind in ("human", "automatic"):
        tracks = info.get("subtitles" if kind == "human" else "automatic_captions") or {}
        tracks = {code: [f for f in formats if f.get("ext") in READABLE] for code, formats in tracks.items()}
        codes = [code for code, formats in tracks.items() if formats]
        if own:  # a human track is often labelled with a variant of the language, such as en-GB
            codes = sorted((c for c in codes if c == own or c.startswith(own + "-")), key=lambda c: c != own)
        elif kind == "automatic":  # every other automatic track is a machine translation
            codes = [c for c in codes if c.endswith("-orig")]
        if codes:
            return kind, codes[0], min(tracks[codes[0]], key=lambda f: READABLE.index(f["ext"]))
    return None


def captions(ydl, info):
    """(cues, note) from the video's own captions, or (None, None) when it has none."""
    track = pick_track(info)
    if not track:
        return None, None
    kind, code, fmt = track
    body = fmt.get("data") or ydl.urlopen(fmt["url"]).read().decode("utf-8", "replace")
    cues = parse_json3(json.loads(body)) if fmt["ext"] == "json3" else parse_vtt(body)
    return cues, f"{kind} captions '{code}'"


def speech(info):
    """(cues, note) from the audio, transcribed on this computer with faster-whisper."""
    for folder in glob.glob(os.path.join(glob.escape(site.getsitepackages()[-1]), "nvidia", "*", "bin")):
        os.add_dll_directory(folder)  # Windows finds the pip-installed CUDA libraries only when told
        os.environ["PATH"] = folder + os.pathsep + os.environ["PATH"]
    import ctranslate2
    from faster_whisper import WhisperModel

    gpu = ctranslate2.get_cuda_device_count() > 0
    name = "large-v3-turbo" if gpu else "small"
    with tempfile.TemporaryDirectory() as folder:
        # Bilibili refuses a request for the whole file, so ask for it in chunks.
        options = {**QUIET, "format": "worstaudio/worst", "http_chunk_size": 5 << 20,
                   "outtmpl": os.path.join(folder, "audio.%(ext)s")}
        with yt_dlp.YoutubeDL(options) as ydl:
            ydl.download([info["webpage_url"]])
        model = WhisperModel(name, device="cuda" if gpu else "cpu", compute_type="float16" if gpu else "int8")
        # One stretch after another. The batched pipeline is three times as fast, but in tests it left out
        # stretches of speech, up to a tenth of one video, and cut off the end of another.
        segments, _ = model.transcribe(str(next(Path(folder).iterdir())), vad_filter=True)
        cues = [(segment.start, " ".join(segment.text.split())) for segment in segments if segment.text.strip()]
    return cues, f"speech-to-text on this computer ({name}); names and numbers may be wrong"


def clock(seconds):
    """Seconds -> mm:ss, or h:mm:ss from an hour on."""
    h, rest = divmod(int(seconds or 0), 3600)
    return f"{h}:{rest // 60:02d}:{rest % 60:02d}" if h else f"{rest // 60:02d}:{rest % 60:02d}"


def render(info, cues, note, window=60):
    """The details of the video, where its words came from, and the words in paragraphs of about a minute."""
    date = info.get("upload_date") or ""
    date = f"{date[:4]}-{date[4:6]}-{date[6:]}" if len(date) == 8 else date
    facts = [info.get("channel") or info.get("uploader"), date,
             clock(info["duration"]) if info.get("duration") else "", info.get("webpage_url")]
    lines = [f"# {info.get('title', '')}", " · ".join(fact for fact in facts if fact)]
    if info.get("chapters"):
        lines.append("Chapters: " + " | ".join(f"[{clock(c.get('start_time'))}] {c.get('title', '')}"
                                               for c in info["chapters"]))
    if (info.get("description") or "").strip():
        lines.append("Description: " + info["description"].strip())
    lines += ["", f"Words: {note}"]
    began = None
    for start, text in cues:
        if began is None or start - began >= window:
            began = start
            lines += ["", f"[{clock(start)}] {text}"]
        else:
            lines[-1] += " " + text
    return "\n".join(lines)


def listing(info):
    """A playlist as its videos, one to a line, because each video is read on its own."""
    lines = [f"# {info.get('title', '')}", "A playlist. Run video-to-text on each video:", ""]
    for entry in info.get("entries") or []:
        lines.append(f"- {clock(entry.get('duration'))} · {entry.get('title', '')} · {entry.get('url')}")
    return "\n".join(lines)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 2:
        sys.exit("usage: video-to-text <url>")
    url = sys.argv[1]
    try:
        # Some sites list their captions only when captions are asked for.
        with yt_dlp.YoutubeDL({**QUIET, "skip_download": True, "writesubtitles": True,
                               "writeautomaticsub": True, "extract_flat": "in_playlist"}) as ydl:
            info = ydl.extract_info(url, download=False)
            if info.get("_type") == "playlist":
                return print(listing(info))
            cues, note = captions(ydl, info)
        if not cues:
            cues, note = speech(info)
        if not cues:
            raise ValueError("the video has no captions and no speech was found in its audio")
    except Exception as error:
        reason = (str(error).strip().splitlines() or [type(error).__name__])[0].removeprefix("ERROR: ")
        hint = " The same video is often on Bilibili or YouTube too." if "douyin" in url.lower() else ""
        sys.exit(f"failed: {reason}{hint}")
    print(render(info, cues, note))


if __name__ == "__main__":
    main()
