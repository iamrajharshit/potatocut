"""Moving pictures for story mode: each scene is one picture, a pack scene or a clip, with a slow camera move and optional layers."""
import html
import shutil
from pathlib import Path

from . import director, effects, motion
from .media import run, tool
from .story import CLIPS, FADE

CSS = """
.scene{position:absolute;inset:0;overflow:hidden}.scene .seen{background:#14100c}.scene .seen,.scene .cam,.scene img,.scene video{position:absolute;inset:0;width:100%;height:100%}
.scene img,.scene video{object-fit:cover}.scene .seen.fade{animation:scene-in var(--fade) linear both}
.scene .cam{animation:var(--go) var(--l) linear both;will-change:transform}
.scene .lens{position:absolute;inset:0;transform-origin:0 0;will-change:transform}.scene .place{position:absolute;inset:0}.scene .open>div>*{overflow:visible!important}.light{position:absolute;inset:0}.flash{position:absolute;inset:0;background:#eef2ff}
.scene .todo{display:grid;place-content:center;gap:1em;padding:12%;text-align:center;background:linear-gradient(#5b3a1c,#1d1420);color:#fff6e3;font-size:34px}
.shade{position:absolute;inset:0;background:linear-gradient(#0006,#0000 22%,#0000 52%,#000a)}
.layer .on{position:absolute;inset:0;animation:scene-in .4s linear both,scene-out .4s linear var(--off) forwards}
.who{position:absolute}.who .way{animation:who-fade .5s cubic-bezier(.2,.7,.2,1) var(--when) both}
.who .way.left{animation-name:who-left;animation-duration:1.1s}.who .way.right{animation-name:who-right;animation-duration:1.1s}.who .way.rise{animation-name:who-rise;animation-duration:.8s}
@keyframes who-on{from{visibility:hidden}to{visibility:visible}}@keyframes who-off{to{visibility:hidden}}
@keyframes who-fade{from{opacity:0}}@keyframes who-left{from{transform:translateX(calc(var(--far-off)*-1))}}@keyframes who-right{from{transform:translateX(var(--far-off))}}@keyframes who-rise{from{opacity:0;transform:translateY(calc(var(--far-off)*.2))}}
@keyframes scene-in{from{opacity:0}}@keyframes scene-out{to{opacity:0}}
@keyframes cam-still{from,to{transform:scale(1.02)}}
@keyframes cam-in{from{transform:scale(1.02)}to{transform:scale(var(--far))}}
@keyframes cam-out{from{transform:scale(var(--far))}to{transform:scale(1.02)}}
@keyframes cam-left{from{transform:scale(var(--far)) translateX(var(--by))}to{transform:scale(var(--far)) translateX(calc(var(--by)*-1))}}
@keyframes cam-right{from{transform:scale(var(--far)) translateX(calc(var(--by)*-1))}to{transform:scale(var(--far)) translateX(var(--by))}}
@keyframes cam-up{from{transform:scale(var(--far)) translateY(var(--by))}to{transform:scale(var(--far)) translateY(calc(var(--by)*-1))}}
@keyframes cam-down{from{transform:scale(var(--far)) translateY(calc(var(--by)*-1))}to{transform:scale(var(--far)) translateY(var(--by))}}
"""


def _camera(s: dict, length: float, front=False) -> str:
    # The part in front moves further than the picture behind it, which gives depth.
    far, by = (1.22, 6) if front else (1.13, 4)
    x, y = s["focus"]
    return f"--go:cam-{s['move']};--l:{length:.3f}s;--far:{far};--by:{by}%;transform-origin:{x}% {y}%"


def figure(tpl, c: dict, uid: str, size, length: float, number: int = 0) -> tuple[str, str]:
    """A character or thing standing at a point of the scene. It moves with the picture, so its feet stay on the ground."""
    (w, h), k = tpl.data["box"], effects.canvas(size)[2] * c.get("size", 100) / 100
    css, use = motion.travel(c, uid, length, size) if c.get("acts") else ("", {})
    if tpl.data.get("rig"):
        css += motion.limbs(tpl.data, c, uid, length, size, number)
        c = {**c, "pose": tpl.data["poses"][0]}
    pose = c.get("pose") or tpl.data["poses"][0]
    rest = pose if isinstance(pose, str) else pose[-1][0]
    if c.get("acts") and not tpl.data.get("rig"):  # an older figure swaps between its poses
        pose = [[pose, 0]] if isinstance(pose, str) else pose
        for a in c["acts"]:
            to = "walk" if a["do"] == "run" else a["do"]
            if to in tpl.data["poses"]:
                pose = [p for p in pose if p[1] < a["start"] or p[1] == 0] + [[to, a["start"]]]
                if a["do"] in motion.TRAVEL:
                    pose.append([rest, a["start"] + a["seconds"]])
        pose = [p for i, p in enumerate(pose) if i + 1 == len(pose) or pose[i + 1][1] > p[1]]
    poses = [[pose, 0]] if isinstance(pose, str) else pose
    paint = "".join(f"--{name}:{(c.get('colors') or {}).get(name, value)};" for name, value in tpl.data.get("colors", {}).items())
    box = f"left:{-w * k / 2:.2f}px;top:{-h * k:.2f}px;width:{w}px;height:{h}px;transform-origin:0 0;transform:scale({k:.5f})"
    body = ""
    for i, (pose, start) in enumerate(poses):  # a change of pose is a swap between copies, like changing a puppet's arm
        one = effects._wrap(tpl, tpl.fill({"uid": f"{uid}-{i}", "pose": pose}), size, f"--len:{length:.3f}s;{paint}", box, f" pose-{pose}")
        turns = [f"who-on .01s linear {start:.3f}s both"] if i else []
        turns += [f"who-off .01s linear {poses[i + 1][1]:.3f}s forwards"] if i + 1 < len(poses) else []
        body += f'<div style="animation:{",".join(turns)}">{one}</div>' if turns else one
    if c.get("flip") and not c.get("acts"):
        body = f'<div style="transform:scaleX(-1)">{body}</div>'
    for part in ("face", "grow", "hop", "go", "seen"):
        if part in use:
            body = f'<div class="{part}" style="{use[part]}">{body}</div>'
    way = c.get("enter")
    if way:
        body = f'<div class="way {way}" style="--when:{c.get("after", 0):.3f}s;--far-off:{size[0]}px">{body}</div>'
    x, y = c["at"]
    return f'<div id="{uid}" class="who" style="left:{x}%;top:{y}%">{body}</div>', css


def _prepare(file: Path, out: Path, name: str, size, fps: int, length: float) -> tuple[str, bool]:
    """Bring a picture or clip to the size needed, so a 12 megapixel photo does not slow the renderer down."""
    w, h = (round(n * 1.2 / 2) * 2 for n in size)
    fit = f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos"
    kind = file.suffix.lower()
    if kind == ".svg":
        shutil.copyfile(file, out / f"{name}.svg")
        return f"{name}.svg", False
    if kind in CLIPS:
        run([tool("ffmpeg"), "-v", "error", "-y", "-stream_loop", "-1", "-i", file, "-t", f"{length + 0.1:.3f}", "-an",
             "-vf", f"fps={fps},{fit},crop={w}:{h},setsar=1", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-g", fps, "-pix_fmt", "yuv420p", out / f"{name}.mp4"])
        return f"{name}.mp4", True
    clear = kind in (".png", ".webp")
    to = f"{name}.{'png' if clear else 'jpg'}"
    run([tool("ffmpeg"), "-v", "error", "-y", "-i", file, "-vf", fit, "-frames:v", "1", *([] if clear else ["-q:v", "2"]), out / to])
    return to, False


def build(t: dict, comp: Path, size, fps: int, lib) -> tuple[list[str], list, list[tuple], str]:
    """HTML for all scenes and layers, the pack templates used, looping ambience as (sound, start, end, volume), and the CSS of the movement."""
    out, used, ambience, css = [], [], [], ""
    scenes = t["scenes"]
    total = t["segments"][-1]["end"]
    for i, (s, seg) in enumerate(zip(scenes, t["segments"])):
        a = seg["start"]
        b = min(total, seg["end"] + (FADE if i + 1 < len(scenes) and scenes[i + 1]["fade"] else 0))
        length, uid, pic = b - a, f"scene{s['id']}", s["picture"]
        look = f"object-position:{s['focus'][0]}% {s['focus'][1]}%"
        shots = s.get("shots")
        world, faces = (1.0, 1.0), []
        lens = f'class="lens" style="{motion.play(uid + "-cam", length)}"' if shots else f'class="cam" style="{_camera(s, length)}"'
        if not pic:
            body = f'<div class="cam todo"><b>Scene {s["id"]}</b><span>{html.escape(str(s["prompt"])[:220] or "No picture yet")}</span></div>'
        elif Path(pic).suffix:
            name, moving = _prepare(Path(pic), comp, uid, size, fps, length)
            if moving:
                # The renderer needs a video at the top level of the page to keep it in step.
                body = f'<div {lens}><video id="{uid}v" data-start="{a:.3f}" data-duration="{length:.3f}" data-track-index="{40 + i % 2}" src="{name}" style="{look}" muted playsinline></video></div>'
            else:
                body = f'<div {lens}><img src="{name}" alt="" style="{look}"></div>'
        else:
            tpl = lib.template(pic, "scene")
            used.append(tpl)
            body = f'<div {lens}><div class="place{" open" if tpl.data.get("world") else ""}">{effects._wrap(tpl, tpl.fill({"uid": uid}), size, f"--len:{length:.3f}s")}</div></div>'
            w, h, _ = effects.canvas(size)
            world = tuple(max(1.0, n / m) for n, m in zip(tpl.data.get("world", (0, 0)), (w, h)))
            ambience += [(f"{tpl.pack.id}/{x['sound']}", a, b, x.get("volume", 1)) for x in tpl.sounds]
        if s.get("cast"):
            people = ""
            for n, c in enumerate(s["cast"]):
                tpl = lib.template(c["who"], "figure")
                used.append(tpl)
                one, move = figure(tpl, c, f"{uid}-{n}", size, length, n + s["id"] * 13)
                people += one
                css += move
                c["lower"] = motion.lower(tpl.data, c, effects.canvas(size)[1])
                faces.append(motion.face(tpl.data) * c.get("size", 100) / effects.canvas(size)[1])
            body += f'<div {lens}>{people}</div>'
        if shots:
            css += motion.camera_css(uid, motion.camera(shots, s.get("cast", []), length, size, world, faces), length, size, effects.canvas(size)[:2])
        if s["front"]:
            name, _ = _prepare(Path(s["front"]), comp, uid + "f", size, fps, length)
            front = lens if shots else f'class="cam" style="{_camera(s, length, True)}"'
            body += f'<div {front}><img src="{name}" alt="" style="{look}"></div>'
        glow, move = director.light(uid, s.get("mood") or "calm", length, s.get("moment"))
        body, css = body + glow, css + move
        if s.get("flash"):
            points = [(0, "opacity:0", "linear")] + [p for f in sorted(s["flash"]) for p in ((f, "opacity:0", "linear"), (f + 0.04, "opacity:.5", "linear"), (f + 0.12, "opacity:.15", "linear"), (f + 0.17, "opacity:.4", "linear"), (f + 0.5, "opacity:0", "linear"))]
            css += motion.track(f"{uid}-flash", points, length)
            body += f'<div class="flash" style="{motion.play(uid + "-flash", length)}"></div>'
        out.append(f'<div id="{uid}" class="clip scene" data-start="{a:.3f}" data-duration="{length:.3f}" data-track-index="{30 + i % 2}">'
                   f'<div class="seen{" fade" if s["fade"] else ""}" style="--fade:{FADE}s">{body}</div></div>')
    if t.get("shade", True) and t["style"] != "none":
        out.append(f'<div id="shade" class="clip shade" data-start="0" data-duration="{total:.3f}" data-track-index="50"></div>')
    for k, (ref, a, b) in enumerate(runs(t)):
        tpl = lib.template(ref, "layer")
        used.append(tpl)
        uid = f"layer{k}"
        out.append(f'<div id="{uid}" class="clip full layer" data-start="{a:.3f}" data-duration="{b - a:.3f}" data-track-index="{51 + k}">'
                   f'<div class="on" style="--off:{b - a - 0.4:.3f}s">{effects._wrap(tpl, tpl.fill({"uid": uid}), size, f"--len:{b - a:.3f}s")}</div></div>')
        ambience += [(f"{tpl.pack.id}/{x['sound']}", a, b, x.get("volume", 1)) for x in tpl.sounds]
    return out, used, ambience, css


def runs(t: dict) -> list[tuple[str, float, float]]:
    """Layers with their start and end. One that is in neighbouring scenes stays on without a break."""
    done, open_ = [], {}
    for s, seg in zip(t["scenes"], t["segments"]):
        for ref in list(open_):
            if ref not in s["layers"]:
                done.append((ref, *open_.pop(ref)))
        for ref in s["layers"]:
            open_[ref] = (open_[ref][0] if ref in open_ else seg["start"], seg["end"])
    return sorted(done + [(ref, *v) for ref, v in open_.items()], key=lambda x: x[1])
