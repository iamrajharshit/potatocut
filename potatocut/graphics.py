"""On-screen graphics. Original designs in plain CSS, sized from the video so they fit any shape.

Each graphic in timeline.json uses times in the original video, like captions do.
"""
import html

from . import effects
from .plan import on_output

END_CARD_SECONDS = 2.5
COLORS = {"dark": "#3b2417", "light": "#fff6e3", "accent": "#e3a93b", "bright": "#f3c766", "hot": "#e5402b"}

CSS = """
@font-face{font-family:"PotatoCut Text";src:url(fonts/Poppins-Medium.ttf)}
#stage{--dark:%(dark)s;--light:%(light)s;--accent:%(accent)s;--bright:%(bright)s;--hot:%(hot)s;--u:%(unit).2fpx}
.clip.g{position:absolute;color:var(--light)}.clip.g small{font-family:"PotatoCut Text",sans-serif}
.clip.g .out{animation:leave .3s ease-in var(--out) forwards}
.clip.g.title{left:6%%;right:6%%;top:9%%}
.clip.g.title b{display:block;width:fit-content;max-width:100%%;font-weight:400;font-size:calc(var(--u)*8.4);line-height:1.22;padding:.18em .4em;background:var(--dark);border-left:.14em solid var(--hot);animation:wipe .5s cubic-bezier(.6,0,.2,1) both}
.clip.g.title small{display:block;width:fit-content;font-size:calc(var(--u)*3.9);padding:.3em .8em;background:var(--accent);color:var(--dark);animation:wipe .45s cubic-bezier(.6,0,.2,1) .25s both}
.clip.g.name_tag{left:6%%;bottom:%(tag)d%%}
.clip.g.name_tag .box{display:flex;flex-direction:column;padding:calc(var(--u)*1.8) calc(var(--u)*3.4);background:var(--light);color:var(--dark);border-radius:calc(var(--u)*1.6);border-bottom:calc(var(--u)*.9) solid var(--accent);animation:slide .5s cubic-bezier(.2,.9,.2,1) both}
.clip.g.name_tag b{font-weight:400;font-size:calc(var(--u)*4.8);line-height:1.3}.clip.g.name_tag small{font-size:calc(var(--u)*3.2)}
.clip.g.points{left:6%%;right:6%%;top:9%%}
.clip.g.points .out{padding:calc(var(--u)*4);background:var(--dark);border-radius:calc(var(--u)*3)}
.clip.g.points h4{margin:0 0 .5em;font-weight:400;font-size:calc(var(--u)*5.4);color:var(--bright)}
.clip.g.points p{display:flex;align-items:center;gap:.6em;margin:.45em 0;font-size:calc(var(--u)*4.6);line-height:1.3;animation:slide .4s cubic-bezier(.2,.9,.2,1) var(--d) both}
.clip.g.points i{flex:none;width:1.7em;height:1.7em;border-radius:50%%;background:var(--accent);color:var(--dark);font-style:normal;display:grid;place-items:center;font-size:.85em}
.clip.g.number{left:0;right:0;top:11%%;text-align:center}
.clip.g.number .out{display:inline-block;padding:calc(var(--u)*2.6) calc(var(--u)*6);background:var(--dark);border-radius:calc(var(--u)*4)}
.clip.g.number b{display:block;font-weight:400;font-size:calc(var(--u)*17);line-height:1.1;color:var(--bright);animation:pop .4s cubic-bezier(.2,1.5,.4,1) both}
.clip.g.number small{font-size:calc(var(--u)*4.2)}
.clip.g.number .n{display:inline-grid}.clip.g.number .n span{grid-area:1/1;opacity:0;animation:tick var(--l) steps(1,end) var(--d)}.clip.g.number .n span:last-child{animation:show .01s linear var(--d) forwards}
.clip.g.label{left:0;right:0;top:12%%;text-align:center}
.clip.g.label b{display:inline-block;font-weight:400;font-size:calc(var(--u)*5.4);padding:.35em .9em;border-radius:2em;background:var(--hot);color:#fff;transform:rotate(-3deg);animation:stamp .4s cubic-bezier(.2,1.5,.4,1) both}
.clip.g.end_card{inset:0;background:var(--dark);display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:8%%;animation:iris .6s cubic-bezier(.6,0,.2,1) both}
.clip.g.end_card b{font-weight:400;font-size:calc(var(--u)*9.5);line-height:1.2;animation:rise .5s ease-out .35s both}
.clip.g.end_card small{margin-top:1em;font-size:calc(var(--u)*4.4);color:var(--bright);animation:rise .5s ease-out .5s both}
.clip.bar{position:absolute;left:0;right:0;top:0;height:calc(var(--u)*1.1);background:#0006}
.clip.bar i{display:block;height:100%%;background:var(--accent);transform-origin:left;animation:fill var(--l) linear both}
@keyframes leave{to{opacity:0;transform:translateY(-6%%)}}@keyframes wipe{from{clip-path:inset(0 100%% 0 0)}to{clip-path:inset(0)}}
@keyframes slide{from{opacity:0;transform:translateX(-30%%)}}@keyframes rise{from{opacity:0;transform:translateY(60%%)}}
@keyframes stamp{from{opacity:0;transform:rotate(8deg) scale(2)}}@keyframes iris{from{clip-path:circle(0)}to{clip-path:circle(75%%)}}
@keyframes fill{from{transform:scaleX(0)}}@keyframes tick{0%%,99%%{opacity:1}100%%{opacity:0}}@keyframes show{to{opacity:1}}
"""


def css(w: int, h: int) -> str:
    unit = min(w, h * 0.75) / 100  # wide videos get slightly smaller graphics
    return CSS % {**COLORS, "unit": unit, "tag": 14 if h > w else 24}


def _e(x) -> str:
    return html.escape(str(x))


def _small(g: dict, key: str) -> str:
    return f"<small>{_e(g[key])}</small>" if g.get(key) else ""


def _count(g: dict) -> str:
    """Counting up, as one element per step so every frame is exact."""
    value, steps = g["value"], 16
    whole = float(value).is_integer()
    show = lambda v: f"{g.get('prefix', '')}{v:,.0f}{g.get('suffix', '')}" if whole else f"{g.get('prefix', '')}{v:,.1f}{g.get('suffix', '')}"
    spans = ""
    for k in range(steps + 1):
        part = 1 - (1 - k / steps) ** 3
        spans += f'<span style="--d:{0.1 + k * 0.05:.2f}s;--l:.05s">{_e(show(value * part))}</span>'
    return f'<span class="n">{spans}</span>'


def _body(g: dict) -> str:
    kind = g["type"]
    if kind == "title":
        return f"<b>{_e(g['text'])}</b>{_small(g, 'sub')}"
    if kind == "name_tag":
        return f'<div class="box"><b>{_e(g["name"])}</b>{_small(g, "role")}</div>'
    if kind == "points":
        head = f"<h4>{_e(g['title'])}</h4>" if g.get("title") else ""
        gap = min(0.7, (g["end"] - g["start"] - 1) / max(1, len(g["items"])))
        return head + "".join(f'<p style="--d:{0.2 + i * max(0.1, gap):.2f}s"><i>{i + 1}</i>{_e(x)}</p>' for i, x in enumerate(g["items"]))
    if kind == "number":
        return f"<b>{_count(g)}</b>{_small(g, 'label')}"
    return f"<b>{_e(g['text'])}</b>"


def end_card(t: dict) -> dict | None:
    return next((g for g in t.get("graphics", []) if g["type"] == "end_card"), None)


def end_seconds(t: dict, lib) -> float:
    g = end_card(t)
    if not g:
        return 0.0
    least = lib.template(g["template"], "title").data.get("min_seconds", 0) if g.get("template") else 0
    return max(g.get("seconds", END_CARD_SECONDS), least)


def build(t: dict, duration: float, total: float, size: tuple[int, int], lib) -> tuple[list[str], list[str], list[tuple]]:
    """HTML for every graphic, warnings for any that cannot be shown, and the sounds they make."""
    out, warnings, cues = [], [], []
    for i, g in enumerate(t.get("graphics", [])):
        track = 10 + i
        if g["type"] == "end_card":
            if g is end_card(t) and g.get("template"):
                clip, notes, cues_ = effects.title(lib.template(g["template"], "title"), g, f"g{i}", duration, total - duration, track, size)
                out += clip
                cues += cues_
                warnings += [f"Graphic {i + 1} ({g['template']}) {n}" for n in notes]
            elif g is end_card(t):
                out.append(f'<div id="g{i}" class="clip g end_card" data-start="{duration:.3f}" data-duration="{total - duration:.3f}" data-track-index="{track}"><b>{_e(g["text"])}</b>{_small(g, "sub")}</div>')
            continue
        spot = on_output(t, g["start"], g["start"] + 0.02)
        if not spot:
            warnings.append(f"Graphic {i + 1} ({g['type']}) starts in a part that was cut, so it is not shown.")
            continue
        a = spot[0]
        length = min(g["end"] - g["start"], duration - a)  # carries on across later cuts
        if length < 0.8:
            warnings.append(f"Graphic {i + 1} ({g['type']}) would show for only {length:.1f} s, so it is skipped.")
            continue
        if g.get("template"):
            clip, notes, sounds = effects.title(lib.template(g["template"], "title"), g, f"g{i}", a, length, track, size)
            out += clip
            cues += sounds
            warnings += [f"Graphic {i + 1} ({g['template']}) {n}" for n in notes]
            continue
        out.append(f'<div id="g{i}" class="clip g {g["type"]}" style="--out:{length - 0.3:.3f}s" data-start="{a:.3f}" data-duration="{length:.3f}" data-track-index="{track}"><div class="out">{_body(g)}</div></div>')
    if t.get("progress_bar"):
        out.append(f'<div id="bar" class="clip bar" data-start="0" data-duration="{duration:.3f}" data-track-index="5"><i style="--l:{duration:.3f}s"></i></div>')
    return out, warnings, cues
