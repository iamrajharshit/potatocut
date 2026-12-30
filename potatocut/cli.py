"""potatocut command line. Every step writes a file, so any step can be redone or edited by hand."""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

from . import __version__
from .media import PotatoError, extract_audio, probe


def load(p: Path) -> dict:
    if not p.is_file():
        raise PotatoError(f"{p} does not exist yet. Run: potatocut plan VIDEO")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise PotatoError(f"{p} is not valid JSON: {e}") from e


def save(p: Path, data: dict) -> None:
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def project(video: Path, work: Path) -> Path:
    name = re.sub(r"[^\w\u0900-\u097F-]+", "-", video.stem).strip("-") or "video"
    return work / name


def default_model(lang: str) -> str:
    # In our test the small model misspelled most Hindi lines; turbo got most of them right.
    return "small" if lang == "en" else "large-v3-turbo"


def make_plan(a) -> Path:
    from .plan import build, output_duration
    from .transcribe import transcribe

    video = a.video.resolve()
    folder = project(video, a.work)
    target = folder / "timeline.json"
    if target.exists() and not a.force:
        raise PotatoError(f"{target} already exists and may hold your edits. Add --force to start again.")
    folder.mkdir(parents=True, exist_ok=True)
    info = probe(video)
    transcript = {"language": a.lang, "regions": []}
    if info["has_audio"]:
        wav = folder / "speech.wav"
        extract_audio(video, wav)
        print("Listening to the speech. The first run downloads the model.", flush=True)
        transcript = transcribe(wav, a.lang, a.model or default_model(a.lang))
    save(folder / "transcript.json", transcript)
    t = build(info, transcript, str(video), a.max_gap)
    t["format"], t["style"] = a.format, a.style
    save(target, t)
    cut = [s for s in t["segments"] if not s["keep"]]
    print(f"{info['duration']:.1f} s in, about {output_duration(t):.1f} s kept, {len(t['captions'])} captions.")
    for s in cut:
        print(f"  cut {s['start']:.1f}-{s['end']:.1f} s ({s['reason']}): {s['text']}")
    for s in t["segments"]:
        if "looks wrong" in s["reason"]:
            print(f"  check {s['start']:.1f}-{s['end']:.1f} s, the text looks wrong: {s['text']}")
    print(f"Edit plan: {target}")
    return folder


def do_render(folder: Path, a) -> None:
    from .render import contact_sheet, render

    t = load(folder / "timeline.json")
    out = a.output or folder / ("draft.mp4" if a.draft else "final.mp4")
    if out.resolve() == Path(t["source"]).resolve():
        raise PotatoError("The output would overwrite your original video. Choose another name.")
    print("Rendering. This is the slow part.", flush=True)
    r = render(t, folder, out, a.draft, a.low_memory)
    for w in r["warnings"]:
        print(f"Note: {w}")
    contact_sheet(out, folder / "review.jpg")
    print(f"Done: {r['output']} ({r['duration']:.1f} s, {r['captions']} captions, {r['graphics']} graphics)\nReview sheet: {folder / 'review.jpg'}")


def doctor(_) -> None:
    import os
    ok = True
    for name, why in [("ffmpeg", "cuts and encodes"), ("ffprobe", "reads video details"), ("node", "runs the renderer"), ("npx", "downloads the renderer")]:
        path = shutil.which(name)
        ok &= bool(path)
        print(f"{'ok     ' if path else 'MISSING'} {name}: {path or why}")
    try:
        import ctranslate2
        import faster_whisper
        gpu = ctranslate2.get_cuda_device_count()
        print(f"ok      faster-whisper {faster_whisper.__version__}, {'NVIDIA card found' if gpu else 'no NVIDIA card found, using the processor'}")
    except ImportError as e:
        ok = False
        print(f"MISSING faster-whisper: {e}")
    print(f"        {os.cpu_count()} processor threads")
    if not ok:
        raise PotatoError("Something is missing. Run scripts/setup.ps1, then open a new terminal.")


def main(argv=None) -> None:
    for stream in (sys.stdout, sys.stderr):  # Hindi text crashes the default Windows console encoding
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="potatocut", description="Cut silences and add captions to a video, on your own PC.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    planning = argparse.ArgumentParser(add_help=False)
    planning.add_argument("video", type=Path)
    planning.add_argument("--lang", choices=["auto", "hi", "en", "hinglish"], default="auto")
    planning.add_argument("--model", help='"small" (default for English), "large-v3-turbo" (default for the rest), "hinglish" for Roman letters, or a model folder')
    planning.add_argument("--max-gap", type=float, default=0.5, help="pauses longer than this many seconds are cut")
    planning.add_argument("--format", choices=["original", "reel"], default="original", help="reel crops to 1080x1920")
    planning.add_argument("--style", choices=["pop", "highlight", "clean", "none"], default="pop")
    planning.add_argument("--force", action="store_true", help="replace an existing plan")
    rendering = argparse.ArgumentParser(add_help=False)
    rendering.add_argument("--draft", action="store_true", help="smaller and faster, for checking")
    rendering.add_argument("--low-memory", action="store_true", help="for 8 GB PCs")
    rendering.add_argument("-o", "--output", type=Path)
    where = argparse.ArgumentParser(add_help=False)
    where.add_argument("--work", type=Path, default=Path("projects"), help="where project folders go")

    sub.add_parser("doctor", help="check that everything is installed")
    sub.add_parser("plan", parents=[planning, where], help="listen to the video and write an edit plan")
    r = sub.add_parser("render", parents=[rendering], help="make the video from a project folder")
    r.add_argument("project", type=Path)
    c = sub.add_parser("check", help="look for mistakes in an edit plan")
    c.add_argument("project", type=Path)
    sub.add_parser("edit", parents=[planning, rendering, where], help="plan and render in one go")
    a = p.parse_args(argv)
    try:
        if a.cmd == "doctor":
            doctor(a)
        elif a.cmd == "plan":
            make_plan(a)
        elif a.cmd == "render":
            do_render(a.project, a)
        elif a.cmd == "check":
            from .plan import check, output_duration
            t = load(a.project / "timeline.json")
            bad = check(t)
            if bad:
                raise PotatoError("- " + "\n- ".join(bad))
            print(f"The plan is fine. The result will be about {output_duration(t):.1f} s.")
        else:
            do_render(make_plan(a), a)
    except PotatoError as e:
        sys.exit(f"Problem: {e}")
