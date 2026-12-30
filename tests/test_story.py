import json

import numpy as np
import pytest

from potatocut import effects, packs, scenes, story, voice
from potatocut.media import PotatoError


@pytest.fixture
def lib(tmp_path, monkeypatch):
    root = tmp_path / "packs"
    for id, data in {
        "yard": {"type": "scene", "ground": [58, 66]},
        "petals": {"type": "layer"},
        "arch": {"type": "layer", "frame": True},
        "gate": {"type": "layer", "frame": True},
        "boy": {"type": "figure", "box": [400, 560], "poses": ["stand", "lift"], "colors": {"cloth": "#c0392b"}},
    }.items():
        d = root / "tale" / "templates" / id
        d.mkdir(parents=True)
        (d / "template.json").write_text(json.dumps(data))
        (d / "template.html").write_text('<div class="x {{pose}}"></div>')
        (d / "style.css").write_text(".x{color:var(--cloth)}")
    (root / "tale" / "pack.json").write_text(json.dumps({"format": 1, "id": "tale", "sounds": {}}))
    monkeypatch.setenv("POTATOCUT_PACKS", str(root))
    assert packs.Pack(root / "tale").problems() == []
    return packs.Library()


def tale(*scenes_, **more):
    s = story.new("t", "hi", "reel")
    s["scenes"] = [{"id": i, "picture": "tale/yard", **x} for i, x in enumerate(scenes_, 1)]
    return {**s, **more}


def told(*lengths):
    out, at = [], 0
    for n in lengths:
        out.append({"start": at, "end": at + n, "times": []})
        at += n
    return {"duration": at, "scenes": out}


def test_phrases_split_at_punctuation_but_never_leave_a_tiny_piece():
    assert voice.phrases("सात साल के एक बच्चे ने, राजा को रोक दिया। बिना लड़े।") == ["सात साल के एक बच्चे ने,", "राजा को रोक दिया। बिना लड़े।"]
    long = "शब्द " * 100
    assert all(len(p) <= voice.LONGEST for p in voice.phrases(long)) and " ".join(voice.phrases(long)).split() == long.split()
    assert voice.phrases("...") == []


def test_resample_keeps_length_and_pitch():
    t = np.arange(2400) / 24000
    x = voice._resample(np.sin(2 * np.pi * 440 * t).astype(np.float32), 24000)
    assert len(x) == 4800 and np.allclose(x[100:-100], np.sin(2 * np.pi * 440 * np.arange(4800) / 48000)[100:-100], atol=0.02)


def test_words_never_start_in_a_pause():
    times = voice.over_regions(["a"] * 10, [(0, 1), (3, 4)])
    assert all(t <= 1 or t >= 3 for t in times) and times == sorted(times) and times[-1] > 3


def test_match_finds_scenes_when_words_are_heard_differently():
    heard = [{"text": w, "start": i, "end": i + 0.8} for i, w in enumerate("इंद्र को गुसा आ गया कृष्णने पर्वत उठाया".split())]
    a, b = voice.match(["इंद्र को गुस्सा आ गया।", "कृष्ण ने पर्वत उठाया।"], heard, 9)
    assert a[0] == 0 and 4 < a[1] <= 5 and a[1] == b[0] and b[1] == 9
    assert abs(b[2][2] - 6) < 0.3
    with pytest.raises(PotatoError):
        voice.match(["यह कुछ और ही कहानी है"], [{"text": "hello", "start": 0, "end": 1}], 2)


def test_good_story_passes(lib, tmp_path):
    s = tale({"say": "एक था राजा।"}, {"seconds": 2, "layers": ["tale/petals", "tale/arch"], "enter": "basic/panels", "hush": 0.5,
             "cast": [{"who": "tale/boy", "pose": "lift", "at": [50, 64], "enter": "left", "colors": {"cloth": "#00ff00"}}]})
    assert story.check(s, tmp_path, lib) == []


@pytest.mark.parametrize("change, word", [
    ({"say": ""}, "seconds"), ({"move": "spin"}, "move"), ({"layers": ["tale/arch", "tale/gate"]}, "frame"), ({"layers": ["tale/yard"]}, "layer"),
    ({"cast": [{"who": "tale/boy"}]}, "feet"), ({"cast": [{"who": "tale/boy", "at": [1, 1], "pose": "fly"}]}, "pose"),
    ({"cast": [{"who": "tale/boy", "at": [1, 1], "colors": {"cloth": "red;}"}}]}, "colors"), ({"cast": [{"who": "tale/boy", "at": [1, 1], "pose": [["stand", 1]]}]}, "starts at 0"), ({"cast": [{"who": "tale/boy", "at": [1, 1], "pose": [["stand", 0], ["fly", 1]]}]}, "fly"), ({"cast": ["x"]}, "cast"), ({"hush": 1}, "hush"),
    ({"voice": "robot"}, "voice"), ({"enter": "basic/none"}, "enter"), ({"focus": [1]}, "focus"), ({"speed": 1}, "speed"), ({"recording": "no.wav"}, "recording"),
])
def test_mistakes_are_named(lib, tmp_path, change, word):
    bad = story.check(tale({"say": "एक था राजा।", **change}), tmp_path, lib)
    assert bad and word in " ".join(bad)


def test_final_needs_pictures_and_draft_does_not(lib, tmp_path):
    s = tale({"seconds": 1, "picture": "pictures/1.png", "prompt": "a <king>"})
    assert story.check(s, tmp_path, lib) == [] and len(story.missing(s, tmp_path)) == 1
    (tmp_path / "story.json").write_text(json.dumps(s))
    with pytest.raises(PotatoError, match="no picture"):
        story.build(tmp_path, final=True)
    t = story.build(tmp_path, final=False)
    html = scenes.build(t, tmp_path, (540, 960), 30, lib)[0][0]
    assert "a &lt;king&gt;" in html


def test_roman_captions_follow_the_hindi_voice(tmp_path):
    s = tale({"say": "एक था राजा।", "caption": "Ek *raja* tha bahut bada"})
    t = story.timeline(s, {"duration": 4, "scenes": [{"start": 0, "end": 4, "times": [0.3, 1, 2], "spoken": 3}]}, tmp_path)
    times = [x for c in t["captions"] for x in c["times"]]
    assert len(times) == 5 and times == sorted(times) and times[0] == 0.3 and times[-1] < 3
    assert "*raja*" in " ".join(c["text"] for c in t["captions"])


def test_fade_overlaps_and_shared_layers_stay_on(lib, tmp_path):
    s = tale({"seconds": 2, "layers": ["tale/petals"]}, {"seconds": 2, "layers": ["tale/petals"]}, {"seconds": 2, "enter": "cut"})
    t = story.timeline(s, told(2, 2, 2), tmp_path)
    assert scenes.runs(t) == [("tale/petals", 0, 4)]
    html = scenes.build(t, tmp_path, (540, 960), 30, lib)[0]
    assert 'data-duration="2.600"' in html[0] and 'data-duration="2.000"' in html[1]


def test_figure_stands_on_its_point(lib):
    tpl = lib.template("tale/boy", "figure")
    html = scenes.figure(tpl, {"who": "tale/boy", "at": [30, 64], "size": 50, "flip": True, "colors": {"cloth": "#00ff00"}}, "u", (1080, 1920), 3)
    assert "left:30%;top:64%" in html and "left:-100.00px;top:-280.00px" in html and "pose-stand" in html and "--cloth:#00ff00" in html and "scaleX(-1)" in html


def test_pose_can_change_during_a_scene(lib):
    c = {"who": "tale/boy", "at": [30, 64], "pose": [["stand", 0], ["lift", 1.5]]}
    html = scenes.figure(lib.template("tale/boy", "figure"), c, "u", (1080, 1920), 3)
    assert "pose-stand" in html and "pose-lift" in html and html.count("1.500s") == 2


def test_music_drops_under_the_voice_and_stops_in_a_hush(lib, tmp_path):
    n = effects.RATE
    voice.save(np.concatenate([np.zeros(4 * n), np.sin(np.arange(2 * n) / 20) * 0.5, np.zeros(6 * n)]).astype(np.float32), tmp_path / "v.wav")
    assert effects.mix([], 12, tmp_path / "x.f32", lib, [("basic/tanpura", 0, 12, 0.35, True)], tmp_path / "v.wav", [(8, 9)])
    x = np.fromfile(tmp_path / "x.f32", dtype=np.float32).reshape(-1, 2)
    level = lambda a, b: float(np.sqrt(np.mean(x[round(a * n):round(b * n)] ** 2)))
    assert level(4.5, 6) < level(1, 3) * 0.6 and level(8.1, 8.9) == 0 and level(9.6, 10) > 0


def test_loops_have_no_jump():
    x = np.stack([np.sin(np.arange(48000 * 6) * 0.01)] * 2, 1).astype(np.float32)
    y = effects._repeat(x, 48000 * 20, False)
    assert len(y) == 48000 * 20 and np.abs(np.diff(y[:, 0])).max() < 0.03
