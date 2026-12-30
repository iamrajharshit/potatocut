import json

import numpy as np
import pytest

from potatocut import director, effects, motion, packs, scenes, story, storyteller, voice
from potatocut.media import PotatoError


@pytest.fixture
def lib(tmp_path, monkeypatch):
    root = tmp_path / "packs"
    for id, data in {
        "yard": {"type": "scene", "ground": [58, 66], "ground_wide": [66, 80]},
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
    s = tale({"seconds": 2, "layers": ["tale/petals"]}, {"seconds": 2, "layers": ["tale/petals"], "enter": "fade"}, {"seconds": 2})
    t = story.timeline(s, told(2, 2, 2), tmp_path)
    assert scenes.runs(t) == [("tale/petals", 0, 4)]
    html = scenes.build(t, tmp_path, (540, 960), 30, lib)[0]
    assert 'data-duration="2.600"' in html[0] and 'data-duration="2.000"' in html[1]


def test_figure_stands_on_its_point(lib):
    tpl = lib.template("tale/boy", "figure")
    html = scenes.figure(tpl, {"who": "tale/boy", "at": [30, 64], "size": 50, "flip": True, "colors": {"cloth": "#00ff00"}}, "u", (1080, 1920), 3)[0]
    assert "left:30%;top:64%" in html and "left:-100.00px;top:-280.00px" in html and "pose-stand" in html and "--cloth:#00ff00" in html and "scaleX(-1)" in html


def test_feet_off_the_ground_give_a_note(lib, tmp_path):
    cast = [{"who": "tale/boy", "at": [50, 75]}]
    s = tale({"say": "एक था राजा।", "cast": cast})
    assert any("58% to 66%" in n for n in story.advice(s, tmp_path, lib))
    assert not any("ground" in n for n in story.advice({**s, "format": "wide"}, tmp_path, lib))


def test_pose_can_change_during_a_scene(lib):
    c = {"who": "tale/boy", "at": [30, 64], "pose": [["stand", 0], ["lift", 1.5]]}
    html = scenes.figure(lib.template("tale/boy", "figure"), c, "u", (1080, 1920), 3)[0]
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


RIG = {"kind": "person", "poses": {p: {**{j: 0 for j in ("fa", "fl", "ba", "bl", "hd", "ln", "ft", "fk", "bt", "bk", "rt", "sk")}, "ba": n, "up": [0, 0]} for p, n in (("stand", 0), ("lift", -160), ("talk", -20), ("walk", 10))},
       "loops": {"walk": {"seconds": 1, "joints": {"ft": [0, 25, 1, 0, "s"], "bt": [0, 25, 1, 0.5, "s"]}}}}


def scene_of(s, tmp_path, at=0):
    return story.timeline(s, told(*[6] * len(s["scenes"])), tmp_path)["scenes"][at]


def test_a_time_can_be_a_spoken_word():
    words, times = "राजा ने, पर्वत देखा। पर्वत उठा।".split(), [0, 0.5, 1, 1.5, 2, 2.5]
    assert story.cue("पर्वत", words, times) == 1 and story.cue("पर्वत#2+0.5", words, times) == 2.5 and story.cue(3, words, times) == 3
    with pytest.raises(PotatoError, match="not in"):
        story.cue("नदी", words, times)


def test_walking_arrives_and_the_camera_follows(lib, tmp_path):
    boy = {"who": "tale/boy", "at": [10, 64], "acts": [{"do": "walk", "start": 1, "seconds": 2, "to": [70, 64]}]}
    c = scene_of(tale({"say": "एक दो तीन चार", "cast": [boy], "shots": [{"at": 0, "on": 1, "zoom": 200}]}), tmp_path)
    who = c["cast"][0]
    assert motion.position(who, 0) == (10, 64) and motion.position(who, 5) == (70, 64) and 10 < motion.position(who, 2)[0] < 70
    path = motion.camera(c["shots"], c["cast"], 6, (1080, 1920), (1.8, 1), [20])
    assert path[0][1] < path[-1][1] and all(p[3] == 200 for p in path)


def test_camera_never_shows_the_edge_of_the_place():
    for zoom in (100, 150, 230):
        for x, y in ((-40, 0), (140, 100)):
            path = motion.camera([{"at": 0, "on": [x, y], "zoom": zoom}], [], 2, (1080, 1920), (1.5, 1), [])
            half = 50 / (zoom / 100)
            assert all(-25 <= px - half + 1e-6 and px + half <= 125 + 1e-6 and -1e-6 <= py - half and py + half <= 100 + 1e-6 for _, px, py, _ in path)


def test_only_the_speaker_moves_the_mouth_and_only_in_own_words(tmp_path):
    s = tale({"lines": [{"text": "राजा ने कहा,"}, {"text": "पानी लाओ अभी।", "by": "tale/boy", "tone": "angry"}], "cast": [{"who": "tale/boy", "at": [50, 64]}]})
    story.prepare(s)
    assert s["scenes"][0]["say"] == "राजा ने कहा, पानी लाओ अभी।" and story.says(s["scenes"][0]) == [None] * 3 + ["tale/boy"] * 3
    cast, _ = story.moves(s["scenes"][0], lambda v: v, [0, 1, 2, 3, 4, 5], 5.5, 6)
    mouth = cast[0]["acts"][0]["mouth"]
    assert len(mouth) == 3 and mouth[0][0] == 3 and mouth[-1][1] <= 5.5


def test_tones_and_character_voices_are_checked(lib, tmp_path):
    s = tale({"lines": [{"text": "एक दो", "tone": "shouty"}, {"text": "तीन", "by": "tale/nobody"}]}, voices={"tale/boy": {"deeper": 40}})
    text = " ".join(story.check(s, tmp_path, lib))
    assert "tone must be" in text and "by must be" in text and "deeper is" in text
    good = tale({"lines": [{"text": "एक दो"}, {"text": "तीन चार", "by": "tale/boy", "tone": "sad", "pause": 1}], "cast": [{"who": "tale/boy", "at": [50, 64]}], "mood": "sad", "moment": "तीन"}, voices={"tale/boy": {"name": "hindi-storyteller-woman", "deeper": -3}})
    assert story.check(good, tmp_path, lib) == [] and [n["tone"] for n in story.delivery(good["scenes"][0])] == ["sad", "sad"]


def test_director_looks_at_the_speaker_and_makes_room_for_big_things():
    boy = {"who": "boy", "at": [30, 64], "acts": []}
    talk = director.shots([boy, {**boy, "at": [70, 64]}], 6, ["a"] * 6, [0, 1, 2, 3, 4, 5], "calm", [(2, 1)])
    assert talk[-1]["on"] == 1 and talk[-1]["zoom"] > 190 and talk[-1]["at"] >= 1.5
    hill = {"who": "hill", "at": [50, 64], "acts": [{"do": "move", "start": 3, "seconds": 1, "to": [50, 30]}]}
    lift = director.shots([boy, hill], 6, [], [], "awe", kinds={"hill": False})
    assert lift[-1].get("view") == "wide" and 2.5 < lift[-1]["at"] < 3


def test_director_stays_calm(lib):
    cast = [{"who": "boy", "at": [30, 64], "called": ["a"], "acts": [{"do": "lift", "start": t, "seconds": 1} for t in range(8)]}]
    for mood in director.MOODS:
        out = director.shots(cast, 9, ["a"] * 9, list(range(9)), mood, [(1, 0)], 5)
        assert len(out) <= 4 and all(b["at"] - a["at"] >= 1.5 for a, b in zip(out[1:], out[2:])) and all(s["drift"] < 2 for s in out)
        assert director.MOODS[mood][3] <= 0.45


def test_mood_is_guessed_from_the_words():
    assert director.feel("इंद्र को गुस्सा आ गया।") == "tense" and director.feel("Raja akela tha aur aansu aa gaye") == "sad" and director.feel("एक गाँव था") == "calm"


def test_own_shots_win_over_the_director(lib, tmp_path):
    s = tale({"say": "एक दो तीन", "cast": [{"who": "tale/boy", "at": [50, 64]}], "shots": [{"at": 0, "view": "close", "on": 1}]}, {"say": "एक दो तीन", "cast": [{"who": "tale/boy", "at": [50, 64]}]})
    assert len(scene_of(s, tmp_path)["shots"]) == 1 and scene_of(s, tmp_path, 1)["shots"]
    s["scenes"][1]["move"] = "in"
    assert not scene_of(s, tmp_path, 1)["shots"]


def test_rig_from_a_strange_pack_may_hold_only_names_and_numbers():
    assert motion.rig_problems(RIG) == []
    for bad in ("x}body{display:none", 1e9, True):
        assert motion.rig_problems({**RIG, "scale": bad})
    assert motion.rig_problems({"poses": {"stand": {"fa}": 0}}}) and motion.rig_problems([])


def test_rig_moves_joints(lib):
    css = motion.limbs({"poses": ["stand"], "rig": RIG}, {"at": [10, 64], "acts": [{"do": "walk", "start": 0, "seconds": 2, "to": [60, 64]}, {"do": "lift", "start": 3, "seconds": 1}]}, "s1", 5, (1080, 1920), 0)
    assert "#s1 .ba" in css and "@keyframes s1-ft" in css


def test_storyteller_keeps_sentences_whole_and_joins_tiny_ones():
    assert storyteller.sentences("सात साल के एक बच्चे ने, राजा को रोक दिया। बिना लड़े। सब खुश थे।") == ["सात साल के एक बच्चे ने, राजा को रोक दिया। बिना लड़े।", "सब खुश थे।"]


def test_storyteller_hears_spelling_differences_as_right_and_wrong_words_as_wrong():
    assert storyteller.differ("ज़मीन दिखनी", "जमीन दिखनि") == 0 and storyteller.differ("पर्वत उठा लिया", "बर्तन हटा दिया") > 0.2


def test_storyteller_reads_again_when_a_word_is_wrong(monkeypatch, tmp_path):
    takes = []
    monkeypatch.setattr(storyteller, "ready", lambda: True)
    monkeypatch.setattr(storyteller, "fetch", lambda v: tmp_path)
    monkeypatch.setattr(storyteller, "treat", lambda x, *a: x)
    s = storyteller.Storyteller("hindi-storyteller", 0.9, {})
    monkeypatch.setattr(s, "take", lambda text, spans, rate, seed: takes.append(seed) or np.full(storyteller.OWN * 2, 0.1, dtype=np.float32))
    monkeypatch.setattr(s, "hear", lambda x: [{"start": i * 0.5, "end": i * 0.5 + 0.4, "text": w} for i, w in enumerate(("राजा वन गया" if len(takes) > 1 else "बाजा धन खाया").split())])
    sound, times = s.read("राजा वन गया", "sad")
    assert takes == [1, 2] and len(times) == 3 and times[1] == pytest.approx(0.5, abs=0.1)


def test_pitch_is_found():
    t = np.arange(storyteller.OWN) / storyteller.OWN
    assert storyteller.pitch(0.5 * np.sin(2 * np.pi * 130 * t), storyteller.OWN) == pytest.approx(130, rel=0.03)


def test_close_shot_follows_a_face_down_when_someone_kneels():
    data = {"rig": {**RIG, "poses": {**RIG["poses"], "kneel": {**RIG["poses"]["stand"], "up": [0, 96]}}}}
    c = {"at": [50, 64], "acts": [{"do": "kneel", "start": 2, "seconds": 0.6}]}
    c["lower"] = motion.lower(data, c, 1920)
    path = motion.camera([{"at": 0, "on": 0, "zoom": 230}], [c], 5, (1080, 1920), (1, 1), [20])
    assert path[-1][2] - path[0][2] == pytest.approx(5, abs=0.1)


def test_every_phrase_gets_a_new_shot():
    boy, old = {"who": "p/boy", "at": [40, 64], "called": ["कान्हा"]}, {"who": "p/old", "at": [60, 64]}
    words = "एक दिन कान्हा आया। उसने पूछा, यह सब क्यों? सब चुप रहे।".split()
    times = [0.1, 0.4, 0.7, 1.2, 2.2, 2.6, 3.8, 4.1, 4.5, 5.6, 5.9, 6.3]
    out = director.cuts([boy, old], 7.5, words, times)
    assert [s["at"] for s in out] == [0, 2.12, 3.72, 5.52] and all(s["cut"] for s in out)
    sizes = [(s.get("on"), s.get("zoom", 100)) for s in out]
    assert all(a[0] != b[0] or abs(a[1] - b[1]) >= 30 for a, b in zip(sizes, sizes[1:]))
    moment = director.cuts([boy, old], 7.5, words, times, moment=4.5)
    assert any(abs(s["at"] - 4.42) < 0.01 and s["zoom"] == 225 for s in moment)


def test_own_camera_style(lib, tmp_path):
    s = tale({"say": "एक दो तीन, चार पाँच छह।", "cast": [{"who": "tale/boy", "at": [50, 64]}]})
    assert all(x["cut"] for x in scene_of(s, tmp_path)["shots"])
    assert not any(x.get("cut") for x in scene_of({**s, "camera": "calm"}, tmp_path)["shots"])
    assert any("camera" in p for p in story.check({**s, "camera": "wild"}, tmp_path, lib))


def test_livelier_voice_keeps_length_and_widens_the_tune():
    rate = storyteller.OWN
    t = np.arange(rate * 2) / rate
    tune = 130 * 2 ** (3 * np.sin(2 * np.pi * 0.8 * t) / 12)
    phase = 2 * np.pi * np.cumsum(tune) / rate
    sound = (0.1 * sum(np.sin(phase * k) / k for k in range(1, 12))).astype(np.float32)
    swing = lambda x: np.ptp(12 * np.log2(np.maximum(storyteller.tune(x, rate)[0], 1e-9)[20:-20]))
    out = storyteller.livelier(sound, rate, 1.6)
    assert len(out) == len(sound) and 1.4 < swing(out) / swing(sound) < 1.75
    assert storyteller.livelier(sound, rate, 1.0) is sound


def test_music_changes_on_a_word(lib, tmp_path):
    s = {**tale({"say": "एक दो"}, {"say": "एक दो तीन", "music": {"song": "basic/tanpura", "from": 5, "after": "तीन"}}), "music": "basic/tanpura"}
    assert not [p for p in story.check(s, tmp_path, lib) if "music" in p]
    m = story.timeline(s, told(2, 3), tmp_path)["music"]
    assert m["changes"][0]["from"] == 5 and 2 < m["changes"][0]["start"] < 5
    s["scenes"][1]["music"]["song"] = "basic/nope"
    assert any("music" in p for p in story.check(s, tmp_path, lib))


def test_own_voices_are_there():
    for who in storyteller.OWN_VOICES:
        codes = np.load(storyteller.VOICE_FOLDER / f"{who}.npy")
        assert codes.shape[1] == 10 and len(codes) > 50
        assert {f"hindi-{who}", f"english-{who}"} <= set(voice.names())


def test_pauses_follow_the_punctuation():
    rate, words = storyteller.OWN, "राजा वन, गया। फिर लौटा।".split()
    t = np.arange(rate * 7) / rate
    sound = (0.2 * np.sin(2 * np.pi * 140 * t)).astype(np.float32)
    for a, b in ((0.5, 1.0), (1.5, 2.2), (2.7, 4.2), (4.7, 5.0)):  # inside a phrase, a comma, a full stop, inside a phrase
        sound[round(a * rate):round(b * rate)] = 0
    done, new, ends = storyteller.breathe(sound, words, [0.0, 1.0, 2.2, 4.2, 5.0], {2: 1.0, 4: 1.0}, {})
    gaps = [(b - a) / rate for a, b, *_ in storyteller.rests(done, words, new)]
    assert len(gaps) == 4 and gaps[0] < 0.13 and gaps[3] < 0.13 and 0.12 < gaps[1] < 0.22 and 0.26 < gaps[2] < 0.42
    assert new == sorted(new) and len(ends) == 1 and new[2] < ends[0] / rate < new[3]
    asked = storyteller.breathe(sound, words, [0.0, 1.0, 2.2, 4.2, 5.0], {2: 1.0, 4: 1.0}, {2: 1.0})[0]
    assert len(asked) > len(done) + rate * 0.4


def test_room_fills_the_silence_softly():
    x = np.zeros(48000, dtype=np.float32)
    x[:10000] = 0.2 * np.sin(np.arange(10000) / 20)
    y = storyteller.room(x, 48000)
    level = lambda a: 20 * np.log10(np.sqrt(np.mean(y[a:a + 2000] ** 2)) + 1e-9)
    assert len(y) == len(x) and level(10200) > level(20000) > level(40000) > -75 and level(40000) < -50


def test_a_sentence_flows_from_one_scene_into_the_next(monkeypatch, tmp_path):
    asked = []

    class Teller:
        def key(self, text, tone):
            return text + tone

        def tell(self, lines):  # half a second for each word
            asked.append([n[0] for n in lines])
            count = [len(n[0].split()) for n in lines]
            return np.ones(sum(count) * voice.RATE // 2, dtype=np.float32), [k / 2 for k in range(sum(count))], [sum(count[:k + 1]) / 2 for k in range(len(count))]

    monkeypatch.setattr(voice, "reader", lambda *a: Teller())
    monkeypatch.setattr(voice, "save", lambda *a: None)
    scenes = [{"id": 1, "say": "एक छोटा लड़का,", "mood": "calm"}, {"id": 2, "say": "आगे आया।", "mood": "calm", "pause": 0.3},
              {"id": 3, "say": "सब चुप थे।", "mood": "calm", "hush": 0.5}]
    told = story.narrate({"voice": {"name": "hindi-vikram"}, "language": "hi", "scenes": scenes}, tmp_path)["scenes"]
    assert asked == [["एक छोटा लड़का,", "आगे आया।"], ["सब चुप थे।"]]  # a hush ends the flow
    assert told[0]["end"] == told[1]["start"] == pytest.approx(0.35 + 1.5)
    assert told[1]["times"] == pytest.approx([1.85, 2.35]) and told[1]["end"] == pytest.approx(1.85 + 1.0 + 0.3 + 0.5)


def test_only_a_voice_program_left_behind_is_stopped(monkeypatch, tmp_path):
    import os
    import subprocess
    import sys

    left = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "zonos3-server"])
    try:
        note = tmp_path / "server.pid"
        killed = []
        monkeypatch.setattr(storyteller.os, "kill", lambda pid, sig: killed.append(pid))
        for owner, pid in ((os.getpid(), left.pid), (999999999, os.getpid())):  # its owner still runs; another program has the number
            note.write_text(f"{owner} {pid}")
            storyteller.clear(note)
        assert killed == []
        if os.path.isdir("/proc"):
            note.write_text(f"999999999 {left.pid}")
            storyteller.clear(note)
            assert killed == [left.pid]
    finally:
        left.terminate()


def test_hard_names_have_a_spelling_that_sounds_right():
    assert storyteller.Storyteller("hindi-vikram", 0.9, {})._spoken("एकलव्य ने कहा।") == "एकलव्व्य ने कहा।"
    assert storyteller.Storyteller("hindi-vikram", 0.9, {"एकलव्य": "एक लव्य"})._spoken("एकलव्य ने कहा।") == "एक लव्य ने कहा।"
    assert storyteller.Storyteller("english-vikram", 0.9, {})._spoken("Ekalavya spoke.") == "Ekalavya spoke."
