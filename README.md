# video-to-text

Give it a video link. It prints what the video says, with timestamps.

```
video-to-text https://www.youtube.com/watch?v=UF8uR6Z6KLc
```

```
# Steve Jobs' 2005 Stanford Commencement Address
Stanford · 2008-03-08 · 15:04 · https://www.youtube.com/watch?v=UF8uR6Z6KLc
Chapters: [00:00] Intro | [01:50] College | [05:38] Love Loss | ...
Description: ...

Words: automatic captions 'en'

[00:00] This program is brought to you by Stanford University. ...

[01:00] ...
```

I made it so that Claude can read a video I paste into a conversation and summarise it or take a note of it. It does one thing, with no options and no sign-in.

## How it works

1. [yt-dlp](https://github.com/yt-dlp/yt-dlp) reads the video's details and its list of captions.
2. If the video has captions in its own language, the program reads them: captions that a person uploaded first, then automatic ones. This takes a few seconds.
3. If it has none, the program downloads the audio only and transcribes it on this computer with [faster-whisper](https://github.com/SYSTRAN/faster-whisper).

The words stay in the language of the video. A translated caption track is never used.

A playlist link prints the list of its videos, one link to a line, and reads none of them: each video is read on its own.

The output goes to standard output. The exit code is 0 when it worked. When it failed, the exit code is 1 and one line on standard error says why.

## Speed

Measured on 2026-12-02 on a Windows computer with an RTX 4090:

| Video | Path | Time |
| --- | --- | --- |
| YouTube, 15 minutes to 3.5 hours | captions | 2 to 13 seconds |
| YouTube, eight videos of 13 to 29 minutes | audio, then speech-to-text | 41 to 101 seconds each |

Speech-to-text reads the audio one stretch after another. faster-whisper's batched pipeline is about three times as fast, but in a test on eight videos it left out about a tenth of the speech of one, in stretches, and cut off the end of another, so the program does not use it.

With an NVIDIA GPU the model is `large-v3-turbo`. Without one, the program uses the `small` model on the CPU, which is much slower and less accurate.

## Sites

- **YouTube.** Most videos have captions.
- **Bilibili.** It shows captions only to a signed-in user, so the program transcribes the audio.
- **Douyin.** It refuses requests without a browser's cookies, so the program fails there. The same video is often on Bilibili or YouTube too.
- Other sites that yt-dlp reads should work in the same way. I have not tried them.

Speech-to-text gets some names, numbers and model codes wrong. The `Words:` line says which path the words came from, so the reader knows how far to trust them.

## Install

```
uv tool install git+https://github.com/yi-li-yang/video-to-text
```

Or from a clone, so that an edit takes effect at once:

```
uv tool install --editable .
```

The first transcription downloads the speech model (about 1.6 GB) from Hugging Face into `~/.cache/huggingface/hub`. After that the model runs on this computer, and no audio or text leaves it.

## Develop

```
uv run pytest
```

All the code is in `video_to_text.py`.
