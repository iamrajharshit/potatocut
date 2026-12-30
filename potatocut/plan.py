"""Turn a transcript into timeline.json: what to keep, what to cut and what the captions say.

All times in the timeline are seconds in the ORIGINAL video, so any part can be edited without shifting the rest.
"""
import re
from difflib import SequenceMatcher
from pathlib import Path

from . import captions as look
from .media import PotatoError
from .packs import Library, item_problems

PAD_BEFORE, PAD_AFTER = 0.10, 0.18
FILLERS = {"um", "umm", "uh", "uhh", "uhm", "erm", "hmm", "hmmm"}
MAX_CHARS, MAX_SECONDS = 28, 2.4


def norm(word: str) -> str:
    # \w alone drops Hindi vowel signs, so keep the whole Devanagari block
    return re.sub(r"[^\w\u0900-\u0963\u0966-\u097F]", "", word.lower())


def is_retake(first: list[str], second: list[str]) -> bool:
    """True when the second try starts with the same words as the first."""
    a, b = [w for w in map(norm, first) if w], [w for w in map(norm, second) if w]
    if len(a) < 3 or len(b) < len(a):
        return False
    return SequenceMatcher(None, " ".join(a), " ".join(b[: len(a)])).ratio() >= 0.85


def build(info: dict, transcript: dict, source: str, max_gap=0.5, max_words=look.DEFAULTS["words"]) -> dict:
    regions = transcript["regions"]
    segments, captions = [], []
    if not regions:
        segments = [{"id": 1, "start": 0.0, "end": round(info["duration"], 3), "keep": True, "reason": "no speech found", "text": ""}]
    spans = []
    for i, r in enumerate(regions):
        words = r["words"]
        texts = [w["text"] for w in words]
        nxt = [w["text"] for w in regions[i + 1]["words"]] if i + 1 < len(regions) else []
        keep, reason = True, "speech"
        if words and is_retake(texts, nxt):
            keep, reason = False, "repeated take, the next try is kept"
        elif words and all(norm(t) in FILLERS for t in texts):
            keep, reason = False, "filler word"
        elif not words:
            reason = "sound without words"
        elif looks_wrong(texts):
            reason = "speech, but the text looks wrong: listen and fix it"
        # Cut fillers inside a sentence only when their times are measured, not estimated.
        pieces = _split_fillers(r) if keep and r["exact"] else [(r["start"], r["end"], words)]
        for a, b, ws in pieces:
            spans.append({"start": a, "end": b, "keep": keep, "reason": reason, "words": ws})

    for i, s in enumerate(spans):
        prev_end = spans[i - 1]["end"] if i else 0.0
        next_start = spans[i + 1]["start"] if i + 1 < len(spans) else info["duration"]
        gap_before, gap_after = s["start"] - prev_end, next_start - s["end"]
        # Short pauses stay whole; long ones shrink to the padding. Neighbours never overlap.
        a = s["start"] - (gap_before / 2 if gap_before <= max_gap and i else min(PAD_BEFORE, gap_before))
        b = s["end"] + (gap_after / 2 if gap_after <= max_gap and i + 1 < len(spans) else min(PAD_AFTER, gap_after))
        segments.append({"id": len(segments) + 1, "start": round(max(0, a), 3), "end": round(min(info["duration"], b), 3),
                         "keep": s["keep"], "reason": s["reason"], "text": " ".join(w["text"] for w in s["words"])})
        if s["words"]:
            captions += _captions(s["words"], len(captions), max_words)
    return {
        "version": 1, "source": source, "language": transcript["language"],
        "video": info, "format": "original", "style": "pop", "caption_style": {**look.DEFAULTS, "words": max_words},
        "segments": segments, "captions": captions, "graphics": [], "progress_bar": False,
        "transitions": [], "sounds": [], "sound_volume": 0.5, "caption_sounds": "all",
    }


def _split_fillers(r: dict) -> list[tuple]:
    pieces, cur, start = [], [], r["start"]
    for w in r["words"]:
        if norm(w["text"]) in FILLERS:
            if cur:
                pieces.append((start, max(start, w["start"]), cur))
            cur, start = [], w["end"]
        else:
            cur.append(w)
    if cur:
        pieces.append((start, max(r["end"], start), cur))
    return pieces or [(r["start"], r["end"], r["words"])]


def _captions(words: list[dict], n: int, max_words: int) -> list[dict]:
    """Short groups of similar size, so no word is left alone on screen."""
    out, sentence = [], []

    def flush():
        i, left = 0, len(sentence)
        while left:
            size = -(-left // -(-left // max_words))  # share the rest out evenly
            while size > 1 and (
                len(" ".join(w["text"] for w in sentence[i:i + size])) > MAX_CHARS
                or sentence[i + size - 1]["end"] - sentence[i]["start"] > MAX_SECONDS
            ):
                size -= 1
            g = sentence[i:i + size]
            out.append({"id": n + len(out) + 1, "start": g[0]["start"], "end": g[-1]["end"],
                        "text": " ".join(w["text"] for w in g), "times": [w["start"] for w in g]})
            i, left = i + size, left - size
        sentence.clear()

    for w in words:
        sentence.append(w)
        if re.search(r"[.!?।]$", w["text"]):
            flush()
    flush()
    return out


def regroup(t: dict, max_words: int) -> None:
    """Change the number of words per caption without losing corrected text."""
    groups, last = [], None
    for c in t["captions"]:
        words = [f"*{w}*" if star else w for w, star in look.marked(c["text"])]
        times = c.get("times", [])
        if len(times) != len(words):
            times = [c["start"] + (c["end"] - c["start"]) * k / max(1, len(words)) for k in range(len(words))]
        ends = [*times[1:], c["end"]]
        new = [{"start": a, "end": max(b, a + 0.01), "text": w} for a, b, w in zip(times, ends, words)]
        # Captions with no pause between them belong together, as long as both sit in the same segment.
        seg = next((s["id"] for s in t["segments"] if s["start"] <= (c["start"] + c["end"]) / 2 <= s["end"]), None)
        if last is not None and seg == last[0] and c["start"] - last[1] < 0.3:
            groups[-1] += new
        else:
            groups.append(new)
        last = (seg, c["end"])
    out = []
    for g in groups:
        out += _captions(g, len(out), max_words)
    t["captions"] = out
    t["caption_style"] = {**look.settings(t), "words": max_words}


def looks_wrong(texts: list[str]) -> bool:
    """Speech models sometimes get stuck and repeat one word."""
    w = [norm(t) for t in texts]
    return any(w[i] and len(set(w[i:i + 4])) == 1 for i in range(len(w) - 3))


GRAPHICS = {
    "title": {"text": str}, "name_tag": {"name": str}, "points": {"items": list},
    "number": {"value": (int, float)}, "label": {"text": str}, "end_card": {"text": str},
}


def check_graphic(g: dict, i: int) -> list[str]:
    kind = g.get("type")
    if kind not in GRAPHICS:
        return [f"Graphic {i}: type must be one of {', '.join(GRAPHICS)}."]
    bad = [f"Graphic {i} ({kind}): needs \"{k}\"." for k, types in GRAPHICS[kind].items()
           if not isinstance(g.get(k), types) or g[k] in ("", [])]
    if kind != "end_card" and not (isinstance(g.get("start"), (int, float)) and isinstance(g.get("end"), (int, float)) and g["end"] > g["start"]):
        bad.append(f"Graphic {i} ({kind}): needs start and end, with end after start.")
    if kind == "points" and isinstance(g.get("items"), list) and len(g["items"]) > 5:
        bad.append(f"Graphic {i} (points): use 5 items or fewer.")
    return bad


STYLES = ("pop", "highlight", "clean", "none")


def _missing(find, *args) -> list[str]:
    try:
        find(*args)
        return []
    except PotatoError as e:
        return [str(e)]


def check_style(style, lib: Library) -> list[str]:
    if style in STYLES:
        return []
    if "/" not in str(style):
        return [f"style must be {', '.join(STYLES)}, or a caption from a pack, such as my-pack/neon."]
    return [f"style: {e}" for e in _missing(lib.template, style, "caption")]


def check_effects(t: dict, lib: Library) -> list[str]:
    bad = check_style(t.get("style"), lib)
    ids = {s["id"] for s in t["segments"]}
    for i, g in enumerate(t.get("graphics", []), 1):
        if "template" in g:
            lost = _missing(lib.template, g["template"], "title")
            bad += [f"Graphic {i}: {e}" for e in lost]
            if g.get("type") not in ("title", "end_card"):
                bad.append(f"Graphic {i}: only a title or end_card can use a template.")
            elif not lost:
                data = lib.template(g["template"], "title").data
                if data.get("end", False) != (g["type"] == "end_card"):
                    bad.append(f"Graphic {i}: {g['template']} is {'an end screen, so use it with type end_card' if data.get('end') else 'a title, not an end screen'}.")
                if data.get("items", {}).get("min") and not g.get("items"):
                    bad.append(f"Graphic {i}: {g['template']} needs \"items\", a list of {data['items']['min']} to {data['items']['max']}.")
            if g.get("items") is not None:
                bad += [f"Graphic {i}: {e}" for e in item_problems(g["items"])]
        if g.get("type") == "end_card" and not _number(g.get("seconds", 2.5), 1.5, 10):
            bad.append(f"Graphic {i} (end_card): seconds must be a number from 1.5 to 10.")
    for i, x in enumerate(t.get("transitions", []), 1):
        if x.get("after") not in ids:
            bad.append(f'Transition {i}: "after" must be the id of a segment.')
        bad += [f"Transition {i}: {e}" for e in _missing(lib.template, x.get("template"), "transition")]
    for i, x in enumerate(t.get("sounds", []), 1):
        if not _number(x.get("at"), 0, t["video"]["duration"]):
            bad.append(f'Sound {i}: "at" must be a time inside the original video, in seconds.')
        if not _number(x.get("volume", 1), 0, 2):
            bad.append(f"Sound {i}: volume must be a number from 0 to 2.")
        bad += [f"Sound {i}: {e}" for e in _missing(lib.sound, x.get("sound"))]
    m = t.get("music")
    if m is not None:
        if not isinstance(m, dict) or not m.get("file") or not _number(m.get("volume", 0.35), 0, 2):
            bad.append('music must look like {"file": "song.mp3", "volume": 0.35}.')
        elif not Path(str(m["file"])).is_file():
            bad += [f"music: {e}" for e in (_missing(lib.sound, m["file"]) if re.fullmatch(r"[a-z0-9-]+/[a-z0-9-]+", str(m["file"])) else [f"{m['file']} was not found."])]
    if not _number(t.get("sound_volume", 0.5), 0, 2):
        bad.append("sound_volume must be a number from 0 to 2.")
    if t.get("caption_sounds", "all") not in ("all", "star", "none"):
        bad.append('caption_sounds must be "all", "star" or "none".')
    return bad


def _number(x, low, high) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and low <= x <= high


def check(t: dict, lib: Library | None = None) -> list[str]:
    """Problems that would break a render, in plain words."""
    bad, last = [], 0.0
    dur = t["video"]["duration"]
    for s in t["segments"]:
        if s["end"] <= s["start"]:
            bad.append(f"Segment {s['id']}: end must be after start.")
        if s["start"] < 0 or s["end"] > dur + 0.05:
            bad.append(f"Segment {s['id']}: outside the video (0 to {dur:.2f} s).")
        if s["start"] < last - 0.001:
            bad.append(f"Segment {s['id']}: overlaps the segment before it.")
        last = max(last, s["end"])
    if not any(s["keep"] for s in t["segments"]):
        bad.append("Every segment is cut, so there is nothing to render.")
    for c in t["captions"]:
        if c["end"] <= c["start"]:
            bad.append(f"Caption {c['id']}: end must be after start.")
    for i, g in enumerate(t.get("graphics", []), 1):
        bad += check_graphic(g, i)
    bad += look.check(t)
    if t.get("format") not in ("original", "reel"):
        bad.append('format must be "original" or "reel".')
    bad += check_effects(t, lib or Library())
    return bad


def on_output(t: dict, start: float, end: float) -> tuple[float, float, float] | None:
    """Where a caption lands in the edited video: (start, end, shift). None if that part was cut."""
    at, mid = 0.0, (start + end) / 2
    for s in t["segments"]:
        if not s["keep"]:
            continue
        if s["start"] <= mid <= s["end"]:
            shift = at - s["start"]
            return max(start, s["start"]) + shift, min(end, s["end"]) + shift, shift
        at += s["end"] - s["start"]
    return None


def output_duration(t: dict) -> float:
    return sum(s["end"] - s["start"] for s in t["segments"] if s["keep"])
