from test_plan import plan, region

from potatocut.graphics import build
from potatocut.plan import check


def with_graphics(*g):
    t = plan(region(1, 5, "one two three"), region(9, 13, "seven eight nine"))
    t["graphics"] = list(g)
    return t


def test_graphics_follow_the_cuts_and_escape_text():
    t = with_graphics({"type": "title", "start": 9.0, "end": 12, "text": "<script>"})
    assert check(t) == []
    out, notes, _ = build(t, 8.5, 8.5, (1080, 1920), None)
    assert 'data-start="4.3' in out[0] and "&lt;script&gt;" in out[0] and not notes


def test_a_graphic_in_a_cut_part_is_reported():
    out, notes, _ = build(with_graphics({"type": "label", "start": 7, "end": 8.5, "text": "x"}), 8.5, 8.5, (1080, 1920), None)
    assert not out and "cut" in notes[0]


def test_mistakes_are_explained():
    bad = check(with_graphics({"type": "sparkle"}, {"type": "title", "start": 3, "end": 2, "text": "x"}, {"type": "number", "start": 1, "end": 3, "value": "5"}))
    assert len(bad) == 3


def test_number_ends_on_the_exact_value():
    out, _, _ = build(with_graphics({"type": "number", "start": 1.5, "end": 4, "value": 16, "suffix": " GB"}), 8.5, 8.5, (1080, 1920), None)
    assert ">16 GB</span></span>" in out[0]
