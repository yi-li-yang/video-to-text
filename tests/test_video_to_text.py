import json
from pathlib import Path

import video_to_text as v

FIXTURES = Path(__file__).parent / "fixtures"


def track(*exts):
    return [{"ext": ext, "url": ext} for ext in exts]


def test_vtt_drops_tags_and_rolling_repeats():
    cues = v.parse_vtt((FIXTURES / "youtube_auto.vtt").read_text())
    assert [text for _, text in cues] == ["hello everyone welcome", "to the patch review", "first the jungle changes"]
    assert cues[-1][0] == 65.11


def test_srt_is_parsed_like_vtt():
    assert v.parse_vtt((FIXTURES / "plain.srt").read_text()) == [
        (1.0, "Sharpen the blade first."), (3.5, "Then set the chipbreaker close to the edge.")]


def test_json3_skips_empty_events_and_normalises_spaces():
    cues = v.parse_json3(json.loads((FIXTURES / "youtube.json3").read_text()))
    assert cues == [(0.0, "hello everyone"), (2.1, "welcome to the review")]


def test_human_captions_in_the_own_language_win():
    info = {"language": "ja", "subtitles": {"ja": track("vtt", "json3")},
            "automatic_captions": {"ja-orig": track("json3"), "en": track("json3")}}
    assert v.pick_track(info) == ("human", "ja", {"ext": "json3", "url": "json3"})


def test_a_human_variant_of_the_language_beats_automatic():
    info = {"language": "en", "subtitles": {"ar": track("vtt"), "en-GB": track("vtt")},
            "automatic_captions": {"en": track("json3")}}
    assert v.pick_track(info)[:2] == ("human", "en-GB")


def test_a_translation_is_never_picked():
    human_translation = {"language": "ja", "subtitles": {"en": track("vtt")},
                         "automatic_captions": {"en": track("json3"), "ja-orig": track("json3"), "ja": track("json3")}}
    assert v.pick_track(human_translation)[:2] == ("automatic", "ja")
    unknown_language = {"subtitles": {}, "automatic_captions": {"en": track("json3"), "zh-orig": track("json3")}}
    assert v.pick_track(unknown_language)[:2] == ("automatic", "zh-orig")


def test_tracks_that_are_not_captions_do_not_count():
    info = {"subtitles": {"danmaku": track("xml"), "live_chat": track("json")}, "automatic_captions": {}}
    assert v.pick_track(info) is None
    assert v.pick_track({}) is None


def test_clock_shows_hours_from_an_hour_on():
    assert v.clock(760) == "12:40"
    assert v.clock(6658) == "1:50:58"


def test_render_gives_details_source_and_paragraphs_by_the_minute():
    info = {"title": "Robot vacuum after a year", "channel": "Owner Lab", "upload_date": "20260301",
            "duration": 2400, "webpage_url": "https://example.com/v", "description": "Bought with my own money.",
            "chapters": [{"start_time": 0, "title": "Intro"}, {"start_time": 760, "title": "Suction test"}]}
    text = v.render(info, [(0, "a"), (30, "b"), (61, "c")], "human captions 'en'")
    assert text.splitlines()[:4] == [
        "# Robot vacuum after a year",
        "Owner Lab · 2026-03-01 · 40:00 · https://example.com/v",
        "Chapters: [00:00] Intro | [12:40] Suction test",
        "Description: Bought with my own money."]
    assert text.endswith("Words: human captions 'en'\n\n[00:00] a b\n\n[01:01] c")


def test_json3_drops_style_tags():
    data = {"events": [{"tStartMs": 0, "segs": [{"utf8": "<b>hello</b> <i>there</i>"}]}]}
    assert v.parse_json3(data) == [(0.0, "hello there")]


def test_a_playlist_is_listed_one_video_to_a_line():
    info = {"title": "Money", "entries": [{"title": "Bonds", "duration": 2077, "url": "https://example.com/a"}]}
    assert v.listing(info).splitlines()[-1] == "- 34:37 · Bonds · https://example.com/a"
