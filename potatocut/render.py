"""timeline.json to finished video: FFmpeg makes the cuts, HyperFrames draws the captions."""
import html
import os
import re
import shutil
from pathlib import Path

from .media import PotatoError, probe, run, tool
from . import captions, effects, graphics, scenes
from .packs import Library
from .plan import check, on_output, output_duration

HYPERFRAMES = "hyperframes@0.10.82"


def output_size(t: dict, draft: bool) -> tuple[int, int]:
    w, h = t["video"]["width"], t["video"]["height"]
    if t["format"] == "reel":
        w, h = 1080, 1920
    scale = min(1, (540 if draft else 1080) / min(w, h))
    return round(w * scale / 2) * 2, round(h * scale / 2) * 2


def snap(t: dict, fps: int) -> dict:
    """Move every cut to a whole frame. Otherwise sound and captions drift apart a little at each cut."""
    segments = [{**s, "start": round(s["start"] * fps) / fps, "end": round(s["end"] * fps) / fps} for s in t["segments"]]
    return {**t, "segments": [s for s in segments if s["end"] > s["start"]]}


def cut(t: dict, source: Path, out: Path, size: tuple[int, int], fps: int) -> None:
    w, h = size
    keep = [s for s in t["segments"] if s["keep"]]
    audio = t["video"]["has_audio"]
    n = len(keep)
    # Phone videos often have an uneven frame rate, so make it even before cutting.
    parts = [f"[0:v]fps={fps},split={n}" + "".join(f"[s{i}]" for i in range(n)) + ";"]
    chain = ""
    for i, s in enumerate(keep):
        d = s["end"] - s["start"]
        parts.append(f"[s{i}]trim={s['start']:.5f}:{s['end']:.5f},setpts=PTS-STARTPTS[v{i}];")
        chain += f"[v{i}]"
        if audio:  # very short fades stop clicks at each cut
            parts.append(f"[0:a]atrim={s['start']:.5f}:{s['end']:.5f},asetpts=PTS-STARTPTS,afade=t=in:d=0.01,afade=t=out:st={max(0, d - 0.01):.3f}:d=0.01[a{i}];")
            chain += f"[a{i}]"
    graph = "".join(parts) + chain + f"concat=n={n}:v=1:a={int(audio)}[v]" + ("[a]" if audio else "") + ";"
    graph += f"[v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1[vo]"
    maps = ["-map", "[vo]"]
    if audio:
        graph += ";[a]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[ao]"
        maps += ["-map", "[ao]", "-c:a", "aac", "-b:a", "192k"]
    script = out.with_suffix(".filter.txt")  # a file, because Windows limits command length
    script.write_text(graph, encoding="utf-8")
    run([tool("ffmpeg"), "-v", "error", "-y", "-i", source, _graph_option(), script, *maps,
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-g", fps, "-pix_fmt", "yuv420p", "-movflags", "+faststart", out])


def _graph_option() -> str:
    """FFmpeg 7 replaced the old way of reading a filter graph from a file."""
    m = re.search(r"version n?(\d+)", run([tool("ffmpeg"), "-version"]).stdout)
    return "-filter_complex_script" if m and int(m[1]) < 7 else "-/filter_complex"


CSS = """
@font-face{font-family:"PotatoCut";src:url(fonts/Poppins-ExtraBold.ttf)}
*{box-sizing:border-box}html,body{margin:0;background:#000}
#stage{position:relative;width:%(w)dpx;height:%(h)dpx;overflow:hidden;font-family:"PotatoCut",sans-serif}
#v{position:absolute;inset:0;width:100%%;height:100%%}
"""


def captions_html(t: dict, duration: float, size: tuple[int, int], template=None) -> tuple[list[str], list[tuple]]:
    placed = []
    for c in t["captions"]:
        spot = on_output(t, c["start"], c["end"])
        if spot and c["text"].strip():
            placed.append((c, *spot))
    out, cues, look = [], [], captions.settings(t)
    for i, (c, a, b, shift) in enumerate(placed):
        limit = placed[i + 1][1] if i + 1 < len(placed) else duration
        b = min(max(b + 0.25, a + 0.5), limit, duration)  # linger a little, never into the next caption
        if b - a < 0.05:
            continue
        words = captions.marked(c["text"])
        times = [x + shift for x in c.get("times", [])]
        if len(times) != len(words):  # the text was edited, so share the time out evenly
            times = [a + (min(c["end"] + shift, b) - a) * k / len(words) for k in range(len(words))]
        timed = [(word, star, max(0, times[k] - a), max(0.08, (times[k + 1] if k + 1 < len(words) else b) - times[k]))
                 for k, (word, star) in enumerate(words)]
        if template:
            clip, sounds = effects.caption(template, f"c{c['id']}", timed, a, b - a, look, size, t.get("caption_sounds", "all"))
            out.append(clip)
            cues += sounds
            continue
        spans = "".join(f'<span{" class=star" if star else ""} style="--d:{d:.3f}s;--l:{length:.3f}s">{html.escape(word)}</span>' for word, star, d, length in timed)
        out.append(f'<div id="c{c["id"]}" class="clip cap {t["style"]}" data-start="{a:.3f}" data-duration="{b - a:.3f}" data-track-index="1"><div>{spans}</div></div>')
    return out, cues


def render(t: dict, folder: Path, out: Path, draft=False, low_memory=False) -> dict:
    lib = Library()
    problems = check(t, lib)
    if problems:
        raise PotatoError("timeline.json has problems:\n- " + "\n- ".join(problems))
    source = Path(t["source"])
    if not source.is_file():
        raise PotatoError(f"The original video has moved: {source}")
    size = output_size(t, draft)
    fps = 60 if t["video"]["fps"] > 50 else 25 if 24.5 < t["video"]["fps"] < 25.5 else 24 if t["video"]["fps"] < 24.5 else 30
    t = snap(t, fps)
    comp = folder / "composition"
    shutil.rmtree(comp, ignore_errors=True)
    (comp / "fonts").mkdir(parents=True)
    story = "scenes" in t
    if story:
        base, duration = comp / "voice.m4a", output_duration(t)
        run([tool("ffmpeg"), "-v", "error", "-y", "-i", source, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000", "-c:a", "aac", "-b:a", "192k", base])
    else:
        base = comp / "cut.mp4"
        cut(t, source, base, size, fps)
        duration = min(output_duration(t), probe(base)["duration"])
    template = lib.template(t["style"], "caption") if "/" in t["style"] else None
    caps, cues = ([], []) if t["style"] == "none" else captions_html(t, duration, size, template)
    out.parent.mkdir(parents=True, exist_ok=True)
    card = graphics.end_card(t)
    total = duration + graphics.end_seconds(t, lib)
    extras, warnings, more = graphics.build(t, duration, total, size, lib)
    moves, notes, sweeps = effects.transitions(t, duration, total, size, lib)
    cues, warnings = cues + more + sweeps, warnings + notes
    for i, s in enumerate(t.get("sounds", []), 1):
        spot = on_output(t, s["at"], s["at"])
        if spot:
            cues.append((spot[0], s["sound"], s.get("volume", 1)))
        else:
            warnings.append(f"Sound {i} ({s['sound']}) is in a part that was cut, so it is not played.")
    loud = t.get("sound_volume", 0.5)
    track = comp / "effects.f32"
    under, shown, ambience, motion = scenes.build(t, comp, size, fps, lib) if story else ([], [], [], "")
    beds = [(ref, a, b, v * loud, False) for ref, a, b, v in ambience]
    if t.get("music"):
        m = t["music"]
        parts = [{"file": m["file"], "start": 0}, *m.get("changes", [])]  # a story can change its music on the way
        for part, after in zip(parts, [*(p["start"] for p in parts[1:]), None]):
            beds.append((part["file"], part["start"], total if after is None else after + 0.35, m.get("volume", 0.35), True, part.get("from", 0), after is not None))
    voice = base if t["video"]["has_audio"] else None
    has_effects = effects.mix([(at, ref, v * loud) for at, ref, v in cues], total, track, lib, beds, voice, (t.get("music") or {}).get("hush", []))
    picture = base
    if story or caps or extras or moves:
        picture = comp / "silent.mp4"
        used = shown + ([template] if template else [])
        used += [lib.template(g["template"], "title") for g in t.get("graphics", []) if g.get("template")]
        used += [lib.template(x["template"], "transition") for x in t.get("transitions", [])]
        draw(t, comp, picture, under + caps + extras + moves, used, duration, total, size, fps, draft, low_memory, motion)
    join(picture, voice, track if has_effects else None, total, bool(card), out)
    return {"output": str(out), "duration": duration, "captions": len(caps), "graphics": len(extras), "transitions": len(moves),
            "sounds": len(cues) if has_effects else 0, "warnings": warnings}


def draw(t: dict, comp: Path, out: Path, clips: list[str], used: list, duration: float, total: float, size, fps: int, draft: bool, low_memory: bool, motion: str = "") -> None:
    w, h = size
    for f in ("Poppins-ExtraBold.ttf", "Poppins-Medium.ttf", "Poppins-OFL.txt"):
        shutil.copyfile(captions.ASSETS / f, comp / "fonts" / f)
    css = CSS % {"w": w, "h": h} + captions.css(t, w, h, comp / "fonts") + graphics.css(w, h)
    css += scenes.CSS + motion if "scenes" in t else ""
    if used:
        css += effects.css(t, size, used, comp / "fonts")
    (comp / "index.html").write_text(
        f'<!doctype html><html lang="{html.escape(str(t["language"]))}"><head><meta charset="utf-8"><title>PotatoCut</title><style>{css}</style></head><body>\n'
        f'<div id="stage" data-composition-id="potatocut" data-start="0" data-duration="{total:.3f}" data-width="{w}" data-height="{h}" data-fps="{fps}" data-no-timeline>\n'
        + ("" if "scenes" in t else f'<video id="v" class="clip" data-start="0" data-duration="{duration:.3f}" data-track-index="0" src="cut.mp4" muted playsinline></video>\n')
        + "\n".join(clips) + "\n</div></body></html>\n", encoding="utf-8")
    cmd = [tool("npx"), "-y", HYPERFRAMES, "render", comp, "-o", out, "--quiet", "--quality", "draft" if draft else "looks"]
    cmd += ["--low-memory-mode"] if low_memory else ["--workers", "2"]
    run(cmd, env={**os.environ, "HYPERFRAMES_NO_TELEMETRY": "1"})
    if not out.is_file():
        raise PotatoError("HyperFrames finished without making a video. Run: npx hyperframes doctor")


def join(picture: Path, voice: Path | None, track: Path | None, total: float, card: bool, out: Path) -> None:
    """Put picture, voice and sound effects together."""
    cmd = [tool("ffmpeg"), "-v", "error", "-y", "-i", picture]
    if voice:
        cmd += ["-i", voice]
    if track:
        cmd += ["-f", "f32le", "-ar", effects.RATE, "-ac", 2, "-i", track]
    cmd += ["-map", "0:v", "-c:v", "copy"]
    encode = ["-c:a", "aac", "-b:a", "192k"]
    pad = f"apad=whole_dur={total:.3f}"  # fills the end card with silence
    limit = "alimiter=limit=0.84:level=disabled"  # keeps loud moments from crackling
    if voice and track:
        cmd += ["-filter_complex", f"[1:a]{pad}[v];[v][2:a]amix=inputs=2:normalize=0:duration=first,{limit}[a]", "-map", "[a]", *encode]
    elif track:
        cmd += ["-map", "1:a", "-af", limit, *encode]
    elif voice:
        cmd += ["-map", "1:a", *(["-af", pad, *encode] if card else ["-c:a", "copy"])]
    run([*cmd, "-movflags", "+faststart", out])


def contact_sheet(video: Path, out: Path, frames=12) -> None:
    d = probe(video)["duration"]
    run([tool("ffmpeg"), "-v", "error", "-y", "-i", video, "-vf", f"fps={frames / d:.5f},scale=270:-2,tile=6x{-(-frames // 6)}", "-frames:v", "1", out])
