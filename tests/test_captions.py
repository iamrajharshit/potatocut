import pytest
from test_plan import plan, region

from potatocut import captions
from potatocut.cli import main
from potatocut.plan import check, regroup


def styled(**kw):
    t = plan(region(1, 4, "one two three four five six"))
    t["caption_style"].update(kw)
    return t


def test_every_built_in_font_ships_with_its_licence(tmp_path):
    for name in captions.FONTS:
        out = captions.css(styled(font=name), 1080, 1920, tmp_path)
        assert "fonts/caption.ttf" in out
    assert len(list(tmp_path.glob("OFL-*.txt"))) == len(captions.FONTS)


def test_settings_reach_the_css(tmp_path):
    out = captions.css(styled(size=200, color="#112233", outline=5, background="#abcdef", position="top", uppercase=True), 1080, 1920, tmp_path)
    for piece in ("#112233", "background:#abcdef", "text-stroke", "top:12%", "uppercase", "font-size:190.1px"):
        assert piece in out


@pytest.mark.parametrize("bad", [
    {"font": "comic"}, {"font": "missing.ttf"}, {"size": 900}, {"size": "big"}, {"color": "red;}"}, {"position": "left"}, {"words": 0}, {"colour": "#ffffff"},
])
def test_mistakes_are_explained(bad):
    assert len(check(styled(**bad))) == 1


def test_old_plans_without_a_caption_style_still_work():
    t = styled()
    del t["caption_style"]
    assert check(t) == []


def test_changing_words_per_caption_keeps_corrected_text():
    t = styled()
    t["captions"][0]["text"] = "ek do teen"
    before = " ".join(c["text"] for c in t["captions"])
    regroup(t, 2)
    assert " ".join(c["text"] for c in t["captions"]) == before
    assert max(len(c["text"].split()) for c in t["captions"]) == 2
    assert check(t) == [] and all(len(c["times"]) == len(c["text"].split()) for c in t["captions"])


def test_style_command_saves_only_valid_changes(tmp_path, capsys):
    import json
    p = tmp_path / "timeline.json"
    p.write_text(json.dumps(styled()), encoding="utf-8")
    main(["style", str(tmp_path), "--font", "baloo", "--size", "130", "--style", "highlight", "--words", "2"])
    t = json.loads(p.read_text(encoding="utf-8"))
    assert (t["caption_style"]["font"], t["caption_style"]["size"], t["style"]) == ("baloo", 130, "highlight")
    saved = p.read_text(encoding="utf-8")
    with pytest.raises(SystemExit):
        main(["style", str(tmp_path), "--color", "blue"])
    assert p.read_text(encoding="utf-8") == saved
