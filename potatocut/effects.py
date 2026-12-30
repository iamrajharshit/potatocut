"""Pack templates placed on the video, transitions between cuts, and the sound effects track.

A cue is (seconds in the edited video, sound such as basic/pop, volume).
"""
import html
from pathlib import Path

import numpy as np

from . import captions, packs
from .media import run, tool

RATE = 48000


def canvas(size: tuple[int, int]) -> tuple[float, float, float]:
    """Templates are designed with a short side of 1080. Returns that canvas and the scale to the real size."""
    w, h = size
    s = min(w, h) / 1080
    return w / s, h / s, s


def _wrap(t: packs.Template, inside: str, size: tuple[int, int], extra: str = "", box: str | None = None, name: str = "") -> str:
    w, h, s = canvas(size)
    box = box or f"left:0;top:0;width:{w:.2f}px;height:{h:.2f}px;transform-origin:0 0;transform:scale({s:.5f})"
    return f'<div class="{t.css_class}{" wide" if w > h else ""}{name}" style="position:absolute;{box};--w:{w:.0f}px;--h:{h:.0f}px;{extra}">{inside}</div>'


def _cues(t: packs.Template, start: float, on: str | None = None) -> list[tuple]:
    return [(start + s.get("at", 0), f"{t.pack.id}/{s['sound']}", s.get("volume", 1)) for s in t.sounds if on is None or s["on"] == on]


def title(t: packs.Template, g: dict, uid: str, start: float, length: float, track: int, size) -> tuple[list[str], list[str], list[tuple]]:
    if length < t.data.get("min_seconds", 0):
        return [], [f"needs at least {t.data['min_seconds']} s but has {length:.1f} s, so it is skipped."], []
    text, sub = str(g["text"]), str(g.get("sub") or "")
    given, need = g.get("items") or [], t.data.get("items")
    items = packs.rows(given[:need["max"]]) if need else []
    notes = [f'"{v}" is longer than {t.data["max_chars"][k]} letters. Check that it fits.'
             for k, v in (("text", text), ("sub", sub), *(("item", r["item"]) for r in items)) if packs.letters(v) > t.data.get("max_chars", {}).get(k, 1e9)]
    if need and not need["min"] <= len(given) <= need["max"]:
        notes.append(f"is made for {need['min']} to {need['max']} items but has {len(given)}." + (" The extra ones are left out." if len(given) > need["max"] else ""))
    if given and not need:
        notes.append("does not show items, so they are left out.")
    lang = packs.script(text)
    body = t.fill({"text": text, "sub": sub, "lang": lang, "script": lang, "sub_lang": packs.script(sub), "uid": uid,
                   "text_size": t.size("text", text), "sub_size": t.size("sub", sub),
                   "items": items, "item_size": min((t.size("item", r["item"]) for r in items), default=0)})
    extra = f"--len:{length:.3f}s;--out:{max(0, length - t.data.get('exit', 0)):.3f}s;--text-len:{max(1, packs.letters(text))};--sub-len:{max(1, packs.letters(sub))};--items:{len(items)}"
    clip = f'<div id="{uid}" class="clip full" data-start="{start:.3f}" data-duration="{length:.3f}" data-track-index="{track}">{_wrap(t, body, size, extra)}</div>'
    return [clip], notes, _cues(t, start)


def caption(t: packs.Template, uid: str, words: list[tuple], start: float, length: float, look: dict, size, sounds: str) -> tuple[str, list[tuple]]:
    """words: (text, starred, delay, seconds until the next word)"""
    inside, cues = "", _cues(t, start, "caption") if sounds == "all" else []
    for i, (word, star, delay, lasts) in enumerate(words):
        lang = packs.script(word)
        body = t.fill({"word": word, "n": i % 4, "lang": lang, "script": lang, "star": "star" if star else "", "uid": f"{uid}-{i}"})
        inside += (f'<span class="word {lang} v{i % 4}{" star" if star else ""}" data-w="{html.escape(word)}" '
                   f'style="--d:{delay:.3f}s;--l:{lasts:.3f}s">{body}</span>')
        if sounds == "all" or (sounds == "star" and star):
            cues += _cues(t, start + delay, "star" if star else "word")
    k = canvas(size)[2] * look["size"] / 100
    anchor = {"bottom": "bottom:0;transform-origin:0 100%%;transform:scale(%.5f)", "top": "top:0;transform-origin:0 0;transform:scale(%.5f)",
              "middle": "top:0;transform-origin:0 0;transform:scale(%.5f) translateY(-50%%)"}[look["position"]] % k
    upper = ";text-transform:uppercase" if look["uppercase"] else ""
    box = f"left:0;width:{size[0] * 0.88 / k:.2f}px;text-align:center;{anchor}{upper}"
    clip = (f'<div id="{uid}" class="clip packcap" data-start="{start:.3f}" data-duration="{length:.3f}" data-track-index="1">'
            + _wrap(t, f'<div class="line">{inside}</div>', size, f"--len:{length:.3f}s", box) + "</div>")
    return clip, cues


def transitions(t: dict, duration: float, total: float, size, lib: packs.Library) -> tuple[list[str], list[str], list[tuple]]:
    joins, at = {}, 0.0
    for s in t["segments"]:
        if s["keep"]:
            at += s["end"] - s["start"]
            joins[s["id"]] = min(at, duration)
    found, notes = [], []
    for i, x in enumerate(t.get("transitions", []), 1):
        if x["after"] not in joins:
            notes.append(f"Transition {i} ({x['template']}) comes after segment {x['after']}, which was cut, so it is not shown.")
        elif joins[x["after"]] >= total - 0.05:
            notes.append(f"Transition {i} ({x['template']}) has nothing after it, so it is not shown.")
        else:
            found.append((joins[x["after"]], i, x))
    out, cues, busy = [], [], 0.0
    for join, i, x in sorted(found, key=lambda f: f[:2]):
        tpl = lib.template(x["template"], "transition")
        start, length = join - tpl.data["cut"], tpl.data["seconds"]
        if start < busy or start + length > total:
            notes.append(f"Transition {i} ({x['template']}) does not fit: it is too close to {'another transition or the start' if start < busy else 'the end'}.")
            continue
        busy = start + length
        uid = f"t{i}"
        out.append(f'<div id="{uid}" class="clip full" data-start="{start:.3f}" data-duration="{length:.3f}" data-track-index="90">'
                   + _wrap(tpl, tpl.fill({"uid": uid}), size, f"--len:{length:.3f}s") + "</div>")
        cues += _cues(tpl, start)
    return out, notes, cues


def css(t: dict, size, used: list[packs.Template], fonts: Path) -> str:
    own = list({x.pack.id: x.pack for x in used}.values())
    return (packs.fonts_css(own, fonts) + ".full{position:absolute;inset:0;overflow:hidden}\n"
            f".packcap{{position:absolute;left:6%;right:6%;height:0;{captions.place(t, *size)}}}\n"
            + "\n".join(x.scoped_css() for x in {x.ref: x for x in used}.values()))


def _sound(file: Path, out: Path, longest: float) -> np.ndarray:
    raw = out.with_suffix(".one")
    run([tool("ffmpeg"), "-v", "error", "-y", "-i", file, "-vn", "-t", longest, "-ac", "2", "-ar", RATE, "-f", "f32le", raw])
    x = np.fromfile(raw, dtype=np.float32).reshape(-1, 2)
    raw.unlink()
    return x


def _repeat(x: np.ndarray, n: int, seamless: bool) -> np.ndarray:
    """At least n samples of a sound. A file that is not made to loop gets a 2 second crossfade at each repeat."""
    if len(x) >= n or not len(x):
        return x[:n]
    if not seamless:
        k = min(2 * RATE, len(x) // 3)
        up = np.sqrt(np.linspace(0, 1, k, dtype=np.float32))[:, None]
        join = x[-k:] * up[::-1] + x[:k] * up
        turn = np.concatenate([join, x[k:-k]])
        return np.concatenate([x[:-k], *[turn] * -(-n // len(turn))])[:n]
    return np.tile(x, (-(-n // len(x)), 1))[:n]


def quieter(voice: Path, n: int, out: Path, low=0.35) -> np.ndarray:
    """Volume of the music at every sample: lower while someone speaks. Short pauses stay low, so it does not pump."""
    x = np.abs(_sound(voice, out, n / RATE)).max(1)
    step = RATE // 20
    x = np.pad(x, (0, -len(x) % step)).reshape(-1, step).max(1)
    talk = x > 0.03 * max(x.max(initial=0), 1e-6)
    hold = 24  # 1.2 s
    near = np.convolve(talk, np.ones(hold), "full")[:len(talk)] + np.convolve(talk[::-1], np.ones(6), "full")[:len(talk)][::-1] > 0
    level = np.where(near, low, 1.0)
    level = np.convolve(np.pad(level, 6, "edge"), np.ones(13) / 13, "valid")
    return np.interp(np.arange(n) / step, np.arange(len(level)) + 0.5, level).astype(np.float32)[:, None]


def mix(cues: list[tuple], total: float, out: Path, lib: packs.Library, beds: list[tuple] = (), voice: Path | None = None, hush: list[tuple] = ()) -> bool:
    """Write sound effects, music and ambience as one raw stereo track. False when there is nothing to hear.

    beds: (pack sound or file, start, end, volume, is music), and for music also the second of the song to begin at,
    and whether other music follows, so it stops quickly in place of fading out. hush: (start, end) where music and ambience stop."""
    cues = [c for c in cues if c[2] > 0 and 0 <= c[0] < total]
    beds = [b for b in beds if b[3] > 0 and b[2] > b[1]]
    if not cues and not beds:
        return False
    track = np.zeros((round(total * RATE), 2), dtype=np.float32)
    for ref, a, b, volume, music, *more in beds:
        skip, followed = more or (0, False)
        ours = not Path(ref).is_file()
        i, n = round(a * RATE), min(round((b - a) * RATE), len(track) - round(a * RATE))
        ahead = round(skip * RATE)
        x = _repeat(_sound(lib.sound(ref) if ours else Path(ref), out, b - a + skip), n + ahead, ours and lib.loops(ref))
        if music:  # songs come at very different volumes, so bring them all to one level first
            x = x * (0.16 / max(1e-4, float(np.sqrt(np.mean(x ** 2)))))
            x = x[ahead:]
            if voice:
                x = x * quieter(voice, len(track), out)[i:i + len(x)]
        x = x * volume
        for k, edge in ((min(len(x) // 2, RATE // 20 if music and a > 0 else RATE // 2), 1), (min(len(x) // 2, RATE * 2 if music and not followed else RATE // 3 if followed else RATE // 2), -1)):
            x[::edge][:k] *= np.linspace(0, 1, k, dtype=np.float32)[:, None]
        track[i:i + len(x)] += x
    for a, b in hush:  # a planned silence before an important line
        t = np.arange(round(max(0, a - 0.25) * RATE), min(len(track), round((b + 0.4) * RATE)))
        track[t] *= np.clip(np.maximum((a - t / RATE) / 0.25, (t / RATE - b) / 0.4), 0, 1).astype(np.float32)[:, None]
    loaded = {}
    for at, ref, volume in cues:
        if ref not in loaded:
            loaded[ref] = _sound(lib.sound(ref), out, 30)
        i = round(at * RATE)
        sound = loaded[ref][: len(track) - i]
        track[i:i + len(sound)] += sound * volume
    track.tofile(out)
    return True
