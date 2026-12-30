"""potatocut command line. Every step writes a file, so any step can be redone or edited by hand."""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

from . import __version__, captions, packs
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


def apply_look(t: dict, a) -> dict:
    """Copy the caption options given on the command line into the plan."""
    look = captions.settings(t)
    for key in captions.DEFAULTS:
        value = getattr(a, key, None)
        if value is not None:
            look[key] = value
    if look["font"] not in captions.FONTS:
        look["font"] = str(Path(look["font"]).resolve())
    t["caption_style"] = look
    if a.style:
        t["style"] = a.style
    return t


def restyle(a) -> None:
    from .plan import check, regroup

    path = a.project / "timeline.json"
    t = load(path)
    if a.words and captions.LIMITS["words"][0] <= a.words <= captions.LIMITS["words"][1]:
        regroup(t, a.words)
    apply_look(t, a)
    bad = check(t)
    if bad:
        raise PotatoError("Nothing was changed.\n- " + "\n- ".join(bad))
    save(path, t)
    print("Caption look: " + ", ".join(f"{k} {v}" for k, v in t["caption_style"].items()) + f", style {t['style']}")
    print(f"To see it: potatocut render \"{a.project}\" --draft")


def list_fonts() -> None:
    for name, (_, _, _, note) in captions.FONTS.items():
        print(f"{name:8} {note}")
    print("Or give the path of any .ttf, .otf, .woff or .woff2 file. For Hindi, it must include Devanagari letters.")


def list_packs() -> None:
    found, notes = packs.installed()
    for p in found.values():
        print(f"{p.name} {p.data.get('version', '')} ({p.folder})")
        for kind in ("caption", "title", "end screen", "transition", "scene", "figure", "layer"):
            for t in p.templates.values():
                if ("end screen" if t.data.get("end") else t.type) == kind:
                    n = t.data.get("items")
                    print(f"  {kind:10} {t.ref:24} {t.data.get('about', t.name)}" + (f" [{n['min']} to {n['max']} items]" if n else "") + (f" [can: {', '.join(t.actions())}]" if kind == "figure" else "")
                          + (f" [feet: {t.ground(False)[0]} to {t.ground(False)[1]}%, wide {t.ground(True)[0]} to {t.ground(True)[1]}%]" if kind == "scene" and t.ground(False) else ""))
        for k, v in p.sounds.items():
            print(f"  {'music' if v.get('kind') == 'music' else 'sound':10} {p.id + '/' + k:24} {v.get('name', '')}")
    for n in notes:
        print(f"Note: {n}")
    print("To install a pack: potatocut packs add FILE.zip")


def manage_packs(a) -> None:
    if not a.action:
        return list_packs()
    if not a.path or not a.path.exists():
        raise PotatoError(f"Give the pack's folder or zip file. {a.path or ''} was not found.")
    if a.action == "add":
        p, replaced = packs.add(a.path)
        print(f"{'Updated' if replaced else 'Installed'} {p.name} in {p.folder}. To see what is in it: potatocut packs")
        return
    p = packs.Pack(a.path)
    bad = p.problems()
    if bad:
        raise PotatoError("- " + "\n- ".join(bad))
    print(f"{p.name} is fine: {len(p.templates)} templates and {len(p.sounds)} sounds.")


def default_model(lang: str) -> str:
    # In our test the small model misspelled most Hindi lines; turbo got most of them right.
    return "small" if lang == "en" else "large-v3-turbo"


def make_plan(a) -> Path:
    from .plan import build, check_style, output_duration
    from .transcribe import transcribe

    problems = captions.check(apply_look({}, a)) + check_style(a.style or "pop", packs.Library())  # before the slow part
    if problems:
        raise PotatoError("\n".join(problems))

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
    t = build(info, transcript, str(video), a.max_gap, a.words or captions.DEFAULTS["words"])
    apply_look(t, a)
    t["format"] = a.format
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

    if (folder / "story.json").is_file():
        from . import story
        t = story.build(folder, not a.draft)
        for n in story.advice(story.read(folder), folder):
            print(f"Note: {n}")
    else:
        t = load(folder / "timeline.json")
    out = a.output or folder / ("draft.mp4" if a.draft else "final.mp4")
    if out.resolve() == Path(t["source"]).resolve():
        raise PotatoError("The output would overwrite your original video. Choose another name.")
    print("Rendering. This is the slow part.", flush=True)
    r = render(t, folder, out, a.draft, a.low_memory)
    for w in r["warnings"]:
        print(f"Note: {w}")
    contact_sheet(out, folder / "review.jpg")
    print(f"Done: {r['output']} ({r['duration']:.1f} s, {r['captions']} captions, {r['graphics']} graphics, {r['transitions']} transitions, {r['sounds']} sounds)\nReview sheet: {folder / 'review.jpg'}")


def do_story(a) -> None:
    from . import story, storyteller, voice

    if a.action == "voices":
        about = {f"{lang}-{who}": f": {what}" for who, (what, _) in storyteller.OWN_VOICES.items() for lang in ("hindi", "english")}
        for k in voice.names():
            print(k + about.get(k, ""))
        print("Your own recording sounds better than any of these. See docs/story.md.")
        return
    if not a.target:
        raise PotatoError('Give a title for "new", or the story\'s folder for the rest.')
    if a.action == "new":
        folder = project(Path(re.sub(r"[./\\]", " ", a.target)), a.work)
        if (folder / "story.json").exists():
            raise PotatoError(f"{folder / 'story.json'} already exists. Choose another title.")
        (folder / "pictures").mkdir(parents=True, exist_ok=True)
        save(folder / "story.json", story.new(a.target, a.lang, a.format))
        print(f"Story file: {folder / 'story.json'}")
        return
    folder = Path(a.target)
    s = story.read(folder)
    if a.action == "check":
        bad = story.check(s, folder)
        if bad:
            raise PotatoError("- " + "\n- ".join(bad))
        for n in story.advice(s, folder):
            print(f"Note: {n}")
        print(f"The story is fine: {len(s['scenes'])} scenes, about {sum(map(story.seconds, s['scenes'])):.0f} s.")
    elif a.action == "pictures":
        gone = story.missing(s, folder)
        for x in gone:
            print(f"Scene {x['id']}: save as {x.get('picture') or 'pictures/' + str(x['id']) + '.png'}\n  {x.get('prompt') or 'No prompt written yet.'}")
        print(f"{len(gone)} of {len(s['scenes'])} pictures missing." if gone else "Every scene has a picture.")
    else:
        t = story.build(folder, False)
        for x in t["segments"]:
            print(f"  scene {x['id']}: {x['start']:.1f}-{x['end']:.1f} s")
        print(f"Narration: {t['source']} ({t['video']['duration']:.1f} s)")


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

    look = argparse.ArgumentParser(add_help=False)
    g = look.add_argument_group("caption look")
    g.add_argument("--style", help="how words appear: pop, highlight, clean, none, or a caption from a pack such as my-pack/neon")
    g.add_argument("--font", help="a name from: potatocut fonts, or the path of a font file")
    g.add_argument("--size", type=float, help="percent of the normal size, 40 to 250")
    g.add_argument("--color", help='text colour, such as "#ffffff"')
    g.add_argument("--highlight", help="colour of the word being spoken, for the highlight style")
    g.add_argument("--outline", type=float, help="outline thickness, 0 to 12")
    g.add_argument("--outline-color")
    g.add_argument("--background", help='box colour behind the text, or "none"')
    g.add_argument("--position", choices=captions.POSITIONS)
    g.add_argument("--uppercase", action=argparse.BooleanOptionalAction, default=None, help="capital letters (English and Hinglish)")
    g.add_argument("--words", type=int, help="most words on screen at once, 1 to 8")
    planning = argparse.ArgumentParser(add_help=False)
    planning.add_argument("video", type=Path)
    planning.add_argument("--lang", choices=["auto", "hi", "en", "hinglish"], default="auto")
    planning.add_argument("--model", help='"small" (default for English), "large-v3-turbo" (default for the rest), "hinglish" for Roman letters, or a model folder')
    planning.add_argument("--max-gap", type=float, default=0.5, help="pauses longer than this many seconds are cut")
    planning.add_argument("--format", choices=["original", "reel"], default="original", help="reel crops to 1080x1920")
    planning.add_argument("--force", action="store_true", help="replace an existing plan")
    rendering = argparse.ArgumentParser(add_help=False)
    rendering.add_argument("--draft", action="store_true", help="smaller and faster, for checking")
    rendering.add_argument("--low-memory", action="store_true", help="for 8 GB PCs")
    rendering.add_argument("-o", "--output", type=Path)
    where = argparse.ArgumentParser(add_help=False)
    where.add_argument("--work", type=Path, default=Path("projects"), help="where project folders go")

    sub.add_parser("doctor", help="check that everything is installed")
    sub.add_parser("plan", parents=[planning, look, where], help="listen to the video and write an edit plan")
    r = sub.add_parser("render", parents=[rendering], help="make the video from a project folder")
    r.add_argument("project", type=Path)
    c = sub.add_parser("check", help="look for mistakes in an edit plan")
    c.add_argument("project", type=Path)
    st = sub.add_parser("style", parents=[look], help="change how the captions look, keeping your edits")
    st.add_argument("project", type=Path)
    sub.add_parser("fonts", help="list the built-in caption fonts")
    pk = sub.add_parser("packs", help="list, install or check template packs")
    pk.add_argument("action", nargs="?", choices=["add", "check"])
    pk.add_argument("path", nargs="?", type=Path)
    so = sub.add_parser("story", help="make a narrated video from a script and pictures")
    so.add_argument("action", choices=["new", "check", "voice", "pictures", "voices"], help="new: start one. check: find mistakes. voice: make only the narration. pictures: list the ones still needed. voices: list computer voices")
    so.add_argument("target", nargs="?", help="a title for new, otherwise the story's folder")
    so.add_argument("--lang", choices=["hi", "en", "hinglish"], default="hi")
    so.add_argument("--format", choices=["reel", "wide", "square"], default="reel")
    so.add_argument("--work", type=Path, default=Path("projects"), help="where project folders go")
    sub.add_parser("edit", parents=[planning, look, rendering, where], help="plan and render in one go")
    a = p.parse_args(argv)
    try:
        if a.cmd == "doctor":
            doctor(a)
        elif a.cmd == "fonts":
            list_fonts()
        elif a.cmd == "packs":
            manage_packs(a)
        elif a.cmd == "story":
            do_story(a)
        elif a.cmd == "style":
            restyle(a)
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
