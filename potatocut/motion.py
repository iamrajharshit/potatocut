"""Movement in story mode: where characters go, and what the camera looks at.

Everything becomes CSS keyframes over the whole scene, so any frame can be drawn on its own.
"""
import math

from . import rig

TRAVEL = ("walk", "run", "move")  # "to" is a place in the scene
OURS = TRAVEL + ("turn", "jump", "shake", "grow", "show", "hide")  # everything else is a pose or an action of the figure
VIEWS = {"wide": 100, "medium": 150, "close": 230}
STEP = 1 / 12  # seconds between camera keyframes
DEPTH = {"far": 0.45, "mid": 0.0, "near": -0.3}


def ease(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def track(name: str, points: list[tuple], length: float) -> str:
    """@keyframes from (second, css, timing) points. The value holds before the first point and after the last."""
    rows, last = [], -1.0
    points = sorted(points, key=lambda p: p[0])
    points = [(0, points[0][1], "linear")] * (points[0][0] > 0) + points
    for t, css, *timing in points:
        at = min(100.0, max(0.0, t / length * 100))
        at = min(100.0, max(at, last + 0.001)) if last >= 0 else at
        if at <= last:  # past the end of the scene
            break
        last = at
        rows.append(f"{at:.3f}%{{{css}{';animation-timing-function:' + timing[0] if timing else ''}}}")
    if last < 100:
        rows.append(f"100%{{{points[-1][1]}}}")
    return f"@keyframes {name}{{{''.join(rows)}}}\n"


def play(name: str, length: float) -> str:
    return f"animation:{name} {length:.3f}s linear both"


def position(c: dict, t: float) -> tuple[float, float]:
    """Where the feet are at a moment, in percent of the scene."""
    x, y = c["at"]
    for a in c.get("acts") or []:
        if a["do"] in TRAVEL and t > a["start"]:
            k = (t - a["start"]) / a["seconds"]
            k = rig.progress(a["do"], k)
            x, y = x + (a["to"][0] - x) * k, y + (a["to"][1] - y) * k
    return x, y


def travel(c: dict, uid: str, length: float, size: tuple[int, int]) -> tuple[str, dict[str, str]]:
    """Keyframes, and the animation for each of the boxes around a figure: go, hop, face, grow, seen."""
    w, h = size
    css, use = "", {}

    def add(part, points):
        nonlocal css
        css += track(f"{uid}-{part}", points, length)
        use[part] = play(f"{uid}-{part}", length)

    acts = c.get("acts") or []
    x, y = x0, y0 = c["at"]
    where = lambda x, y: f"transform:translate({(x - x0) * w / 100:.1f}px,{(y - y0) * h / 100:.1f}px)"
    go = [(0, where(x, y), "linear")]
    side = -1 if c.get("flip") else 1
    face = [(0, f"transform:scaleX({side})", "linear")]

    def turn(at):  # a puppet turns by going thin and wide again
        face.extend([(at, f"transform:scaleX({-side})", "ease-in-out"), (at + 0.24, f"transform:scaleX({side})", "linear")])

    for a in acts:
        if a["do"] in TRAVEL:
            steps = max(2, round(a["seconds"] * 15))
            for i in range(steps):  # the same curve the legs follow, so feet do not slide
                p = rig.progress(a["do"], i / steps)
                go.append((a["start"] + a["seconds"] * i / steps, where(x + (a["to"][0] - x) * p, y + (a["to"][1] - y) * p), "linear"))
            if a["do"] != "move" and abs(a["to"][0] - x) > 0.5:
                now = 1 if a["to"][0] > x else -1
                if now != side:
                    side = now
                    turn(a["start"])
            x, y = a["to"]
            go += [(a["start"] + a["seconds"], where(x, y), "linear")]
        elif a["do"] == "turn":
            side = -side
            turn(a["start"])
    if len(go) > 1:
        add("go", go)
    if side != 1 or len(face) > 1:
        add("face", face)
    hop = []
    for a in acts:
        s, d = a["start"], a["seconds"]
        if a["do"] == "jump":
            up = a.get("height", 12) * h / 100
            hop += [(s, "transform:none", "cubic-bezier(.2,.6,.4,1)"), (s + d / 2, f"transform:translateY({-up:.1f}px)", "cubic-bezier(.6,0,.8,.4)"), (s + d, "transform:none", "linear")]
        elif a["do"] == "shake":
            n = max(2, round(d * 14))
            far = a.get("strength", 1) * w * 0.006
            hop += [(s + d * i / n, f"transform:translateX({far * (-1) ** i if 0 < i < n else 0:.1f}px)", "linear") for i in range(n + 1)]
    if hop:
        add("hop", hop)
    big, grow = 1.0, []
    for a in acts:
        if a["do"] == "grow":
            grow += [(a["start"], f"transform:scale({big:.3f})", "cubic-bezier(.45,0,.4,1)")]
            big = a["size"] / 100
            grow += [(a["start"] + a["seconds"], f"transform:scale({big:.3f})", "linear")]
    if grow:
        add("grow", grow)
    seen = [(a["start"] + d, f"opacity:{o}", "linear") for a in acts if a["do"] in ("show", "hide")
            for d, o in ((0, int(a["do"] == "hide")), (a["seconds"], int(a["do"] == "show")))]
    if seen:
        add("seen", seen)
    return css, use


def camera(shots: list[dict], cast: list[dict], length: float, size: tuple[int, int], world: tuple[float, float], faces: list[float]) -> list[tuple]:
    """The camera over the scene as (second, x, y, zoom), with x and y in percent. A cut has two entries at nearly the same time.

    world: how wide and high the place is, compared with the screen. faces: how far above
    the feet each face is, in percent of the screen."""
    def aim(s: dict, t: float) -> tuple[float, float, float]:
        zoom = s.get("zoom") or VIEWS[s.get("view", "wide")]
        on = s.get("on")
        if isinstance(on, int):
            x, y = position(cast[on], t)
            if zoom >= 190:  # a close shot looks at the face, in the upper part of the screen, so captions do not cover it
                down = 0.0
                for at, low in cast[on].get("lower", []):  # someone who kneels or sits has a lower face
                    if t >= at:
                        down += (low - down) * ease(min(1.0, (t - at) / 0.8))
                y += 12 * 100 / zoom - faces[on] + down
            else:  # further out, the feet keep their height on the screen
                y -= (cast[on]["at"][1] - 50) * 100 / zoom
        else:
            x, y = on or (50, 50)
        if s.get("drift"):
            zoom += s["drift"] * (t - s["at"])
        half = 50 / (zoom / 100)
        lim = lambda v, span: min(max(v, 50 - span * 50 + half), 50 + span * 50 - half) if span * 50 >= half else 50
        return lim(x, world[0]), lim(y, world[1]), zoom

    shots = sorted(shots, key=lambda s: s["at"])
    out = []
    for i, s in enumerate(shots):
        begin = s["at"] if i else 0
        end = shots[i + 1]["at"] if i + 1 < len(shots) else length
        glide = 0 if i == 0 or s.get("cut") else s.get("seconds", 1.2)
        n = max(1, math.ceil((end - begin) / STEP))
        for k in range(n + 1):
            t = begin + (end - begin) * k / n
            if k == n and i + 1 < len(shots):
                t -= 0.002
            now = aim(s, t)
            if glide and t - begin < glide:
                old, m = aim(shots[i - 1], t), ease((t - begin) / glide)
                now = tuple(a + (b - a) * m for a, b in zip(old, now))
            if s.get("shake") and t - begin < s["shake"]:
                fade = 1 - (t - begin) / s["shake"]
                now = (now[0] + 0.9 * fade * math.sin(t * 61), now[1] + 0.6 * fade * math.sin(t * 47 + 1), now[2] + 2 * fade)
            out.append((t, *now))
    return out


def camera_css(uid: str, path: list[tuple], length: float, size: tuple[int, int], canvas: tuple[float, float]) -> str:
    w, h = size
    points, layers = [], {k: [] for k, v in DEPTH.items() if v}
    for t, x, y, zoom in path:
        z = zoom / 100
        points.append((t, f"transform:translate({w / 2 - z * x * w / 100:.2f}px,{h / 2 - z * y * h / 100:.2f}px) scale({z:.4f})"))
        for k in layers:
            layers[k].append((t, f"transform:translate({(x - 50) * canvas[0] / 100 * DEPTH[k]:.2f}px,{(y - 50) * canvas[1] / 100 * DEPTH[k] * 0.5:.2f}px)"))
    css = track(f"{uid}-cam", points, length)
    for k, p in layers.items():
        css += track(f"{uid}-{k}", p, length) + f"#{uid} .place .{k}{{{play(f'{uid}-{k}', length)}}}\n"
    return css


def limbs(data: dict, c: dict, uid: str, length: float, size: tuple[int, int], number: int) -> str:
    """CSS for the inside of a figure that has a rig: arms, legs, head and mouth."""
    pose = c.get("pose") or data["poses"][0]
    acts = [{"do": p, "start": t if t else -0.5, "seconds": 0.4} for p, t in ([[pose, 0]] if isinstance(pose, str) else pose)]
    moods = data["rig"].get("moods") or {}
    if c.get("mood") in moods:
        acts[0]["mood"] = c["mood"]
    mouth, unit = [], min(size) / 1080
    here = c["at"]
    for a in c.get("acts") or []:
        if a["do"] == "speak":
            mouth += a["mouth"]
        elif a["do"] in ("walk", "run"):
            far = math.dist([here[0] * size[0], here[1] * size[1]], [a["to"][0] * size[0], a["to"][1] * size[1]]) / 100 / unit
            acts.append({"do": a["do"], "start": a["start"], "seconds": a["seconds"], "distance": max(1, far), **{k: a[k] for k in ("mood", "tear") if k in a}})
        elif a["do"] not in OURS:
            acts.append({k: a[k] for k in ("do", "start", "seconds", "until", "mouth", "mood", "tear") if k in a})
        here = a.get("to", here)
    return rig.css(f"#{uid}", data["rig"], acts, length, f"{uid}-", mouth, number, c.get("size", 100), bool(c.get("flip"))) + "\n"


def face(data: dict) -> float:
    """How far above the feet the face of a figure is, in pixels."""
    return data["box"][1] * data.get("face", 60) / 100 * (data.get("rig") or {}).get("scale", 1)


def lower(data: dict, c: dict, screen: float) -> list[tuple[float, float]]:
    """How far a face comes down in each pose, in percent of the screen, such as when someone kneels."""
    poses, k = (data.get("rig") or {}).get("poses", {}), c.get("size", 100) / 100 * (data.get("rig") or {}).get("scale", 1) * 100 / screen
    first = c.get("pose") if isinstance(c.get("pose"), str) else None
    named = [(-1.0, first)] + [(a["start"], a["do"]) for a in c.get("acts") or []]
    return [(t, poses[p].get("up", [0, 0])[1] * k) for t, p in named if p in poses]


def rig_problems(data) -> list[str]:
    """A rig comes from a stranger's pack, and its names and numbers end up in CSS. So it may hold nothing else."""
    import re

    name = re.compile(r"[a-z][a-z0-9_-]{0,20}")
    number = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool) and abs(x) <= 2000

    def fine(x, depth=0):
        if isinstance(x, dict):
            return depth < 5 and len(x) <= 80 and all(isinstance(k, str) and name.fullmatch(k) and fine(v, depth + 1) for k, v in x.items())
        if isinstance(x, list):
            return len(x) <= 80 and all(fine(v, depth + 1) for v in x)
        return number(x) or (isinstance(x, str) and bool(name.fullmatch(x)))

    if not isinstance(data, dict) or not isinstance(data.get("poses"), dict) or not data["poses"] or not fine(data):
        return ["rig needs poses, and may hold only short names and numbers"]
    try:
        for do in set(rig.can(data)) - set(OURS) | {"walk"} & set(rig.can(data)):
            rig.css("#x", data, [{"do": do, "start": 0, "seconds": 0.1}], 0.2, "x-")
    except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError, AttributeError) as e:
        return [f"rig does not work: {type(e).__name__} {e}"]
    return []
