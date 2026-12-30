"""timeline.json to finished video: FFmpeg makes the cuts, HyperFrames draws the captions."""
import html
import os
import re
import shutil
from pathlib import Path

from .media import PotatoError, probe, run, tool
from . import graphics
from .plan import check, on_output, output_duration

HYPERFRAMES = "hyperframes@0.10.82"
ASSETS = Path(__file__).parent / "assets"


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
video{position:absolute;inset:0;width:100%%;height:100%%}
.cap{position:absolute;left:6%%;right:6%%;bottom:%(bottom)d%%;text-align:center;color:#fff;font-size:%(font)dpx;line-height:1.3;text-shadow:0 .05em .2em #000c,0 0 .06em #000}
.cap span{display:inline-block;margin:0 .13em}
.pop span{animation:pop .22s cubic-bezier(.2,1.5,.4,1) var(--d) both}
.highlight span{animation:hot var(--l) steps(1,end) var(--d)}
@keyframes pop{from{opacity:0;transform:translateY(.35em) scale(.75)}}
@keyframes hot{0%%{color:#f3c766}100%%{color:#fff}}
"""


def captions_html(t: dict, duration: float) -> list[str]:
    placed = []
    for c in t["captions"]:
        spot = on_output(t, c["start"], c["end"])
        if spot and c["text"].strip():
            placed.append((c, *spot))
    out = []
    for i, (c, a, b, shift) in enumerate(placed):
        limit = placed[i + 1][1] if i + 1 < len(placed) else duration
        b = min(max(b + 0.25, a + 0.5), limit, duration)  # linger a little, never into the next caption
        if b - a < 0.05:
            continue
        words = c["text"].split()
        times = [x + shift for x in c.get("times", [])]
        if len(times) != len(words):  # the text was edited, so share the time out evenly
            times = [a + (min(c["end"] + shift, b) - a) * k / len(words) for k in range(len(words))]
        spans = ""
        for k, word in enumerate(words):
            d = max(0, times[k] - a)
            length = max(0.08, (times[k + 1] if k + 1 < len(words) else b) - times[k])
            spans += f'<span style="--d:{d:.3f}s;--l:{length:.3f}s">{html.escape(word)}</span>'
        out.append(f'<div id="c{c["id"]}" class="clip cap {t["style"]}" data-start="{a:.3f}" data-duration="{b - a:.3f}" data-track-index="1">{spans}</div>')
    return out


def render(t: dict, folder: Path, out: Path, draft=False, low_memory=False) -> dict:
    problems = check(t)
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
    base = comp / "cut.mp4"
    cut(t, source, base, size, fps)
    duration = min(output_duration(t), probe(base)["duration"])
    caps = [] if t["style"] == "none" else captions_html(t, duration)
    out.parent.mkdir(parents=True, exist_ok=True)
    card = graphics.end_card(t)
    total = duration + (graphics.END_CARD_SECONDS if card else 0)
    extras, warnings = graphics.build(t, duration, total)
    if not caps and not extras:
        shutil.copyfile(base, out)
        return {"output": str(out), "duration": duration, "captions": 0, "graphics": 0, "warnings": warnings}
    w, h = size
    for f in ("Poppins-ExtraBold.ttf", "Poppins-Medium.ttf", "Poppins-OFL.txt"):
        shutil.copyfile(ASSETS / f, comp / "fonts" / f)
    css = CSS % {"w": w, "h": h, "font": round(min(w * 0.088, h * 0.075)), "bottom": 24 if h > w else 9} + graphics.css(w, h)
    (comp / "index.html").write_text(
        f'<!doctype html><html lang="{html.escape(str(t["language"]))}"><head><meta charset="utf-8"><title>PotatoCut</title><style>{css}</style></head><body>\n'
        f'<div id="stage" data-composition-id="potatocut" data-start="0" data-duration="{total:.3f}" data-width="{w}" data-height="{h}" data-fps="{fps}" data-no-timeline>\n'
        f'<video id="v" class="clip" data-start="0" data-duration="{duration:.3f}" data-track-index="0" src="cut.mp4" muted playsinline></video>\n'
        + "\n".join(caps + extras) + "\n</div></body></html>\n", encoding="utf-8")
    silent = comp / "silent.mp4"
    cmd = [tool("npx"), "-y", HYPERFRAMES, "render", comp, "-o", silent, "--quiet", "--quality", "draft" if draft else "looks"]
    cmd += ["--low-memory-mode"] if low_memory else ["--workers", "2"]
    run(cmd, env={**os.environ, "HYPERFRAMES_NO_TELEMETRY": "1"})
    if not silent.is_file():
        raise PotatoError("HyperFrames finished without making a video. Run: npx hyperframes doctor")
    # apad fills the end card with silence; -shortest stops it at the last frame
    sound = ["-af", f"apad=whole_dur={total:.3f}", "-c:a", "aac", "-b:a", "192k"] if card else ["-c:a", "copy"]
    audio = ["-map", "1:a", *sound] if t["video"]["has_audio"] else []
    run([tool("ffmpeg"), "-v", "error", "-y", "-i", silent, "-i", base, "-map", "0:v", *audio, "-c:v", "copy", "-movflags", "+faststart", out])
    return {"output": str(out), "duration": duration, "captions": len(caps), "graphics": len(extras), "warnings": warnings}


def contact_sheet(video: Path, out: Path, frames=12) -> None:
    d = probe(video)["duration"]
    run([tool("ffmpeg"), "-v", "error", "-y", "-i", video, "-vf", f"fps={frames / d:.5f},scale=270:-2,tile=6x{-(-frames // 6)}", "-frames:v", "1", out])
