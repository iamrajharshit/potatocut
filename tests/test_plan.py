from potatocut.plan import build, check, is_retake, looks_wrong, norm, on_output, output_duration
from potatocut.render import captions_html
from potatocut.transcribe import assign, spread

INFO = {"duration": 20.0, "width": 1920, "height": 1080, "fps": 30.0, "has_audio": True}


def region(a, b, text, exact=False):
    return {"start": a, "end": b, "words": spread(text, a, b), "exact": exact}


def plan(*regions, **kw):
    return build(INFO, {"language": "en", "regions": list(regions)}, "x.mp4", **kw)


def test_long_pause_is_cut_and_short_pause_stays():
    t = plan(region(1, 3, "one two three"), region(3.4, 5, "four five six"), region(9, 11, "seven eight nine"))
    s = t["segments"]
    assert s[0]["end"] == s[1]["start"]
    assert s[2]["start"] - s[1]["end"] > 3
    assert 6 < output_duration(t) < 7
    assert check(t) == []


def test_repeated_take_keeps_the_second_try():
    t = plan(region(1, 3, "First open your phone settings and"), region(5, 8, "First, open your phone settings and tap battery"))
    assert [s["keep"] for s in t["segments"]] == [False, True]


def test_hindi_retake_and_vowel_signs():
    assert norm("दोस्तों,") == "दोस्तों"
    assert norm("है।") == "है"
    assert is_retake("सबसे पहले अपने फोन".split(), "सबसे पहले अपने फोन की सेटिंग खोलिए".split())
    assert not is_retake("यह काम करता है".split(), "आज मैं एक तरीका बताऊंगी".split())


def test_filler_inside_a_sentence_is_cut_only_with_measured_times():
    words = [{"start": 1, "end": 1.5, "text": "so"}, {"start": 1.6, "end": 2.4, "text": "um,"}, {"start": 2.5, "end": 3, "text": "listen"}]
    r = {"start": 1, "end": 3, "words": words}
    exact = plan({**r, "exact": True})
    assert "um," not in " ".join(c["text"] for c in exact["captions"])
    assert check(exact) == []
    assert not any(s["start"] < 2.0 < s["end"] for s in exact["segments"])
    assert "um," in " ".join(c["text"] for c in plan({**r, "exact": False})["captions"])


def test_captions_follow_the_cuts():
    t = plan(region(1, 3, "one two three"), region(9, 11, "seven eight nine"))
    a, b, _ = on_output(t, 9, 11)
    first = t["segments"][0]
    assert abs(a - (first["end"] - first["start"] + 0.1)) < 0.01
    t["segments"][1]["keep"] = False
    assert on_output(t, 9, 11) is None


def test_edited_caption_text_and_html_are_safe():
    t = plan(region(1, 3, "one two three"))
    t["captions"][0]["text"] = "<b>bas</b> bolo aur dekho"
    out = "".join(captions_html(t, 2.0, (1080, 1920))[0])
    assert out.count("<span") == 4 and "&lt;b&gt;" in out


def test_no_speech_keeps_the_whole_video():
    t = plan()
    assert output_duration(t) == 20.0 and check(t) == []


def test_check_finds_mistakes():
    t = plan(region(1, 3, "one two three"))
    t["segments"][0].update(end=0.5)
    t["style"] = "sparkle"
    assert len(check(t)) >= 2


def test_stuck_text_is_flagged():
    assert looks_wrong("बहुत अपने अपने अपने अपने".split())
    assert not looks_wrong("bahut bahut dhanyavaad".split())


def test_word_outside_every_region_goes_to_the_nearest():
    r = assign([{"start": 3.1, "end": 3.2, "text": "hi"}], [(0, 1), (3.3, 5)])
    assert r[1]["words"] and not r[0]["words"]


def test_cuts_land_on_whole_frames():
    from potatocut.render import snap
    t = snap(plan(region(1.013, 3.007, "one two three"), region(9, 11.111, "seven eight nine")), 30)
    assert all(abs(x * 30 - round(x * 30)) < 1e-6 for s in t["segments"] for x in (s["start"], s["end"]))
