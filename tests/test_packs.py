import json
import zipfile

import numpy as np
import pytest
from test_plan import plan, region

from potatocut import effects, packs
from potatocut.media import PotatoError
from potatocut.plan import check, regroup
from potatocut.render import captions_html, join

SIZE = (1080, 1920)


@pytest.fixture
def pack(tmp_path, monkeypatch):
    """A small pack with one template of each type, not installed yet."""
    monkeypatch.setenv("POTATOCUT_PACKS", str(tmp_path / "installed"))
    root = tmp_path / "shop"
    (root / "sounds").mkdir(parents=True)
    (root / "sounds/a.wav").write_bytes((packs.BUILT_IN / "basic/sounds/pop.wav").read_bytes())
    (root / "pack.json").write_text(json.dumps({"format": 1, "id": "shop", "name": "Shop", "sounds": {"a": {"file": "sounds/a.wav"}}}))
    for id, kind, text, more in [
        ("sign", "title", '<b style="font-size:{{text_size}}px">{{text}}</b>{{#sub}}<small>{{sub}}</small>{{/sub}}',
         {"exit": 0.25, "min_seconds": 1, "max_chars": {"text": 8}, "fit": {"text": {"max": 100, "width": 200, "default": 0.5}}}),
        ("ink", "caption", "<b>{{word}}</b>", {"sounds": [{"sound": "a", "on": "word"}, {"sound": "a", "on": "star", "volume": 0.5}]}),
        ("door", "transition", "<i></i>", {"seconds": 1, "cut": 0.5, "sounds": [{"sound": "a", "at": 0.2}]}),
    ]:
        d = root / "templates" / id
        d.mkdir(parents=True)
        (d / "template.json").write_text(json.dumps({"type": kind, **more}))
        (d / "template.html").write_text(text)
        (d / "style.css").write_text(f"b{{color:red;animation:{id}-in 1s}}@keyframes {id}-in{{from{{opacity:0}}}}")
    return root


def three_parts():
    return plan(region(1, 3, "one two three"), region(5, 7, "four five six"), region(9, 11, "seven eight nine"))


def test_built_in_pack_is_valid():
    p = packs.Pack(packs.BUILT_IN / "basic")
    assert p.problems() == [] and len(p.templates) == 3 and len(p.sounds) == 4


def test_install_from_zip_then_update(pack, tmp_path):
    z = tmp_path / "shop.zip"
    with zipfile.ZipFile(z, "w") as f:
        for p in pack.rglob("*"):
            f.write(p, "some folder/" + str(p.relative_to(pack)))
    assert packs.add(z)[1] is False
    assert packs.add(z)[1] is True
    assert set(packs.installed()[0]) == {"shop", "basic"}


@pytest.mark.parametrize("file, bad", [
    ("template.html", "<script>alert(1)</script>"), ("template.html", '<b onclick="x()">a</b>'), ("template.html", '<img src="https://a.b/c.png">'),
    ("template.html", '<b style="background:&#117;rl(https://a.b)">x</b>'), ("template.html", '<svg><use href="https://a.b/x#y"/></svg>'),
    ("style.css", "b{background:url(https://a.b/c.png)}"), ("style.css", "b{background:u\\72l(//a.b)}"), ("style.css", "@import 'x.css';"),
    ("style.css", "b{background:u/**/rl(x);background:url( '../../secret.png' )}"), ("style.css", "}body{display:none}"), ("style.css", "@keyframes other{from{top:0}}"),
])
def test_unsafe_or_wrong_packs_are_refused(pack, file, bad):
    (pack / "templates/sign" / file).write_text(bad)
    with pytest.raises(PotatoError):
        packs.add(pack)
    assert "shop" not in packs.installed()[0]


def test_files_outside_the_pack_are_refused(pack, tmp_path):
    (tmp_path / "secret.wav").write_bytes(b"x")
    (pack / "pack.json").write_text(json.dumps({"format": 1, "id": "shop", "sounds": {"a": {"file": "../secret.wav"}}}))
    assert any("missing" in p for p in packs.Pack(pack).problems())
    (pack / "run.exe").write_bytes(b"x")
    assert any("run.exe" in p for p in packs.Pack(pack).problems())


def test_one_broken_pack_does_not_stop_the_others(pack):
    packs.add(pack)
    (packs.folders()[0] / "shop/pack.json").write_text("{")
    found, notes = packs.installed()
    assert set(found) == {"basic"} and len(notes) == 1


def test_css_stays_inside_the_template(pack):
    css = packs.Pack(pack).templates["sign"].scoped_css()
    assert css.startswith(".t-shop-sign{") and "@keyframes shop__sign-in{" in css and "animation:shop__sign-in 1s" in css


def test_title_fills_and_fits_text(pack):
    t = packs.Pack(pack).templates["sign"]
    clip, notes, _ = effects.title(t, {"text": "<Hi> बड़ी बात"}, "g0", 2, 3, 10, SIZE)
    assert "&lt;Hi&gt;" in clip[0] and "<small>" not in clip[0] and "--out:2.750s" in clip[0] and notes
    assert t.size("text", "ab") == 100 and t.size("text", "a" * 10) == 40
    assert effects.title(t, {"text": "a"}, "g0", 2, 0.5, 10, SIZE)[0] == []


def test_pack_captions_mark_words_and_make_sounds(pack):
    packs.add(pack)
    t = three_parts()
    t["style"] = "shop/ink"
    t["captions"][0]["text"] = "ek *बड़ी* baat"
    assert check(t) == []
    lib = packs.Library()
    out, cues = captions_html(t, 6, SIZE, lib.template("shop/ink", "caption"))
    assert 'class="word hi v1 star"' in out[0] and "*" not in out[0]
    assert len(cues) == 9 and sum(c[2] == 0.5 for c in cues) == 1
    t["caption_sounds"] = "star"
    assert len(captions_html(t, 6, SIZE, lib.template("shop/ink", "caption"))[1]) == 1


def test_emphasis_survives_regrouping():
    t = three_parts()
    t["captions"][0]["text"] = "*one two* three"
    regroup(t, 1)
    assert [c["text"] for c in t["captions"][:3]] == ["*one*", "*two*", "three"]


def test_transition_covers_the_cut(pack):
    packs.add(pack)
    t = three_parts()
    first = t["segments"][0]
    t["transitions"] = [{"after": first["id"], "template": "shop/door"}]
    out, notes, cues = effects.transitions(t, 6.8, 6.8, SIZE, packs.Library())
    join_at = first["end"] - first["start"]
    assert f'data-start="{join_at - 0.5:.3f}"' in out[0] and notes == [] and cues[0][0] == pytest.approx(join_at - 0.3)


def test_transitions_that_cannot_show_are_reported():
    t = three_parts()
    a, b, c = (s["id"] for s in t["segments"])
    t["segments"][1]["keep"] = False
    t["transitions"] = [{"after": x, "template": "basic/flash"} for x in (a, a, b, c)]
    out, notes, _ = effects.transitions(t, 4.5, 4.5, SIZE, packs.Library())
    assert len(out) == 1 and len(notes) == 3


def test_wrong_names_are_explained():
    t = three_parts()
    t.update(style="nope/x", transitions=[{"after": 99, "template": "basic/nope"}], sounds=[{"sound": "basic/pop", "at": -1}, {"sound": "basic/boom", "at": 1}])
    assert len(check(t)) == 5


def test_effects_land_at_the_right_time_and_reach_the_video(tmp_path):
    from potatocut.media import run, tool
    lib, raw = packs.Library(), tmp_path / "fx.f32"
    assert effects.mix([(1.0, "basic/click", 0.5), (9.0, "basic/pop", 1)], 2.0, raw, lib)
    x = np.fromfile(raw, dtype=np.float32).reshape(-1, 2)
    assert len(x) == 96000 and not x[:48000].any() and np.abs(x[48000:48200]).max() > 0.1
    assert not effects.mix([(1.0, "basic/pop", 0)], 2.0, raw.with_name("no"), lib)
    clip, out = tmp_path / "v.mp4", tmp_path / "out.mp4"
    run([tool("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:d=2", "-f", "lavfi", "-i", "anullsrc=r=48000", "-t", 2, clip])
    for voice in (clip, None):
        join(clip, voice, raw, 2.0, False, out)
        run([tool("ffmpeg"), "-v", "error", "-y", "-i", out, "-vn", "-f", "f32le", "-ac", 1, "-ar", 48000, tmp_path / "heard"])
        y = np.abs(np.fromfile(tmp_path / "heard", dtype=np.float32))
        assert abs(int(np.argmax(y > 0.05)) / 48000 - 1.0) < 0.03
