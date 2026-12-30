"""Story mode: story.json (script, source, scenes and pictures) becomes a narrated video.

story.json is the only file to edit. The narration and timeline.json are made again from it at every render.
"""
import json
import re
from pathlib import Path

from . import captions as look
from . import voice
from .media import PotatoError
from .packs import Library
from .plan import _captions, check_effects, check_graphic

SIZES = {"reel": (1080, 1920), "wide": (1920, 1080), "square": (1080, 1080)}
MOVES = ("in", "out", "left", "right", "up", "down", "still")
PICTURES = (".jpg", ".jpeg", ".png", ".webp", ".svg")
CLIPS = (".mp4", ".mov", ".webm", ".mkv")
SOUNDS = (".wav", ".mp3", ".ogg", ".m4a", ".flac", ".aac", ".opus")
LEAD, TAIL, GAP, FADE = 0.35, 0.8, 0.45, 0.6
WORDS_PER_SECOND = 2.3  # Hindi read calmly
KEYS = {"version", "title", "language", "format", "source", "voice", "sayings", "music", "music_volume", "style", "caption_style",
        "caption_sounds", "sound_volume", "shade", "progress_bar", "scenes", "end_card", "notes"}
SCENE_KEYS = {"id", "say", "caption", "picture", "cast", "front", "prompt", "move", "focus", "layers", "enter", "sounds", "graphics", "seconds",
              "pause", "hush", "recording", "voice", "origin", "notes"}


def new(title: str, language: str, shape: str) -> dict:
    return {
        "version": 1, "title": title, "language": language, "format": shape,
        "source": {"text": "", "where": "", "retelling": ""},
        "voice": {"name": "english-man" if language == "en" else "hindi-man", "speed": 0.9}, "sayings": {},
        "music": "basic/tanpura", "music_volume": 0.35, "style": "pop", "caption_style": {"words": 4}, "scenes": [
            {"id": 1, "say": "", "picture": "", "prompt": "", "move": "in", "origin": ""}],
        "end_card": {"text": "", "sub": ""},
    }


def seconds(scene: dict) -> float:
    """A guess, before the narration exists."""
    said = len(str(scene.get("say") or "").split())
    return scene.get("seconds") or said / WORDS_PER_SECOND + scene.get("pause", GAP)


def _inside(folder: Path, name) -> Path:
    p = Path(str(name))
    return p if p.is_absolute() else folder / p


def is_pack(ref) -> bool:
    return bool(re.fullmatch(r"[a-z0-9-]+/[a-z0-9-]+", str(ref)))


def picture(folder: Path, name) -> Path | str | None:
    """A pack scene's name, a file, or None when the picture does not exist yet."""
    if not name:
        return None
    p = _inside(folder, name)
    if p.is_file():
        return p
    return str(name) if is_pack(name) else None


def missing(s: dict, folder: Path) -> list[dict]:
    return [x for x in s["scenes"] if picture(folder, x.get("picture")) is None]


def check(s: dict, folder: Path, lib: Library | None = None) -> list[str]:
    """Problems that would break the video, in plain words."""
    lib, bad = lib or Library(), []
    num = lambda x, lo, hi: isinstance(x, (int, float)) and not isinstance(x, bool) and lo <= x <= hi

    def found(where, fn, *args):
        try:
            return fn(*args)
        except PotatoError as e:
            bad.append(f"{where}: {e}")

    bad += [f'"{k}" is not a story setting.' for k in s if k not in KEYS]
    if s.get("format") not in SIZES:
        bad.append(f"format must be {', '.join(SIZES)}.")
    v = s.get("voice")
    if not isinstance(v, dict) or not (v.get("file") or v.get("name")):
        bad.append('voice needs "name" for a computer voice, or "file" for your own recording.')
        v = {}
    elif v.get("file"):
        if not _inside(folder, v["file"]).is_file():
            bad.append(f"voice: the recording {v['file']} was not found.")
    elif v["name"] not in voice.VOICES:
        bad.append(f"voice: name must be one of {', '.join(voice.VOICES)}.")
    if not num(v.get("speed", 0.9), 0.6, 1.4):
        bad.append("voice: speed must be a number from 0.6 to 1.4.")
    if not isinstance(s.get("sayings", {}), dict):
        bad.append('sayings must look like {"written word": "how to say it"}.')
    if s.get("music"):
        if is_pack(s["music"]):
            found("music", lib.sound, s["music"])
        elif not _inside(folder, s["music"]).is_file():
            bad.append(f"music: {s['music']} was not found.")
    if not num(s.get("music_volume", 0.35), 0, 2):
        bad.append("music_volume must be a number from 0 to 2.")
    scenes = s.get("scenes")
    if not isinstance(scenes, list) or not scenes or not all(isinstance(x, dict) for x in scenes):
        return bad + ["scenes must be a list with at least one scene."]
    if [x.get("id") for x in scenes] != list(range(1, len(scenes) + 1)):
        bad.append("Number the scenes 1, 2, 3 and so on, in order.")
    for i, x in enumerate(scenes, 1):
        at = f"Scene {i}"
        bad += [f'{at}: "{k}" is not a scene setting.' for k in x if k not in SCENE_KEYS]
        said = str(x.get("say") or "").strip()
        if not said and not num(x.get("seconds"), 0.5, 30):
            bad.append(f'{at}: needs "say", or "seconds" for a silent scene.')
        if not said and v.get("file"):
            bad.append(f"{at}: a silent scene cannot be used with one recording of the whole story. Record scene by scene instead.")
        if said and not voice.phrases(said):
            bad.append(f"{at}: say has no words in it.")
        if x.get("voice") and x["voice"] not in voice.VOICES:
            bad.append(f"{at}: voice must be one of {', '.join(voice.VOICES)}.")
        if x.get("recording") and not _inside(folder, x["recording"]).is_file():
            bad.append(f"{at}: the recording {x['recording']} was not found.")
        for key in ("picture", "front"):
            p = picture(folder, x.get(key))
            if isinstance(p, str) and key == "picture":
                found(at, lib.template, p, "scene")
            elif isinstance(p, Path) and p.suffix.lower() not in PICTURES + (CLIPS if key == "picture" else ()):
                bad.append(f"{at}: {key} must be a picture{' or a video clip' if key == 'picture' else ''}, not {p.suffix or p.name}.")
            elif key == "front" and x.get(key) and not isinstance(p, Path):
                bad.append(f"{at}: front must be a picture file with a clear background. {x[key]} was not found.")
        if x.get("move", "in") not in MOVES:
            bad.append(f"{at}: move must be {', '.join(MOVES)}.")
        f = x.get("focus", [50, 50])
        if not (isinstance(f, list) and len(f) == 2 and all(num(n, 0, 100) for n in f)):
            bad.append(f"{at}: focus must be two percentages from the left and top, such as [50, 40].")
        if not num(x.get("pause", GAP), 0, 5):
            bad.append(f"{at}: pause must be a number from 0 to 5.")
        if not num(x.get("hush", 0), 0, 3) or (x.get("hush") and (i == 1 or v.get("file"))):
            bad.append(f"{at}: hush must be 0 to 3 seconds. It cannot be used in the first scene or with one recording of the whole story.")
        layers = x.get("layers", [])
        if not isinstance(layers, list) or len(layers) > 3:
            bad.append(f"{at}: layers must be a list of up to 3 names.")
        else:
            used = [found(at, lib.template, n, "layer") for n in layers]
            if sum(bool(t and t.data.get("frame")) for t in used) > 1:
                bad.append(f"{at}: use only one frame at a time.")
        cast = x.get("cast", [])
        if not isinstance(cast, list) or len(cast) > 12:
            bad.append(f"{at}: cast must be a list of up to 12 characters or things.")
            cast = []
        for c in cast:
            tpl = found(at, lib.template, c.get("who"), "figure") if isinstance(c, dict) else bad.append(f'{at}: each one in cast looks like {{"who": "pack/name", "at": [50, 64]}}.')
            if not tpl:
                continue
            who, spot = f"{at}: {c['who']}", c.get("at")
            bad += [f'{who}: "{k}" is not a cast setting.' for k in c if k not in ("who", "pose", "at", "size", "flip", "enter", "after", "colors")]
            if not (isinstance(spot, list) and len(spot) == 2 and all(num(n, -50, 150) for n in spot)):
                bad.append(f'{who} needs "at": where the feet stand, in percent from the left and top, such as [50, 64].')
            pose = c.get("pose") or tpl.data["poses"][0]
            turns = [[pose, 0]] if isinstance(pose, str) else pose
            if not (isinstance(turns, list) and turns and all(isinstance(p, list) and len(p) == 2 and num(p[1], 0, 60) for p in turns)
                    and turns[0][1] == 0 and all(p[1] < q[1] for p, q in zip(turns, turns[1:]))):
                bad.append(f'{who}: pose is a name, or a list with times that starts at 0, such as [["stand", 0], ["lift", 2.5]].')
                turns = []
            bad += [f"{who} has no pose {p[0]!r}. It has: {', '.join(tpl.data['poses'])}." for p in turns if p[0] not in tpl.data["poses"]]
            if not num(c.get("size", 100), 10, 400) or not num(c.get("after", 0), 0, 30) or not isinstance(c.get("flip", False), bool):
                bad.append(f"{who}: size is 10 to 400, after is 0 to 30 seconds, and flip is true or false.")
            if c.get("enter") not in (None, "left", "right", "rise", "fade"):
                bad.append(f"{who}: enter must be left, right, rise or fade.")
            paint = c.get("colors") or {}
            if not isinstance(paint, dict) or not all(k in tpl.data.get("colors", {}) and re.fullmatch(r"#[0-9a-fA-F]{6}", str(v)) for k, v in paint.items()):
                bad.append(f"{who}: colors can change {', '.join(tpl.data.get('colors', {})) or 'nothing'}, each to a colour like #c0392b.")
        enter = x.get("enter", "fade")
        if enter not in ("fade", "cut"):
            found(f"{at}: enter", lib.template, enter, "transition")
        for n in x.get("sounds", []):
            if not isinstance(n, dict) or not num(n.get("after", 0), 0, 60) or not num(n.get("volume", 1), 0, 2):
                bad.append(f'{at}: a sound looks like {{"sound": "basic/ding", "after": 0.5, "volume": 0.8}}.')
            else:
                found(at, lib.sound, n.get("sound"))
        for g in x.get("graphics", []):
            if not isinstance(g, dict) or not num(g.get("after", 0), 0, 60) or not num(g.get("seconds", 3), 0.8, 30):
                bad.append(f'{at}: a graphic needs "after" and "seconds" as numbers.')
    return bad


def advice(s: dict, folder: Path) -> list[str]:
    """Things worth fixing that do not stop a render."""
    out, scenes = [], s["scenes"]
    src = s.get("source") or {}
    if not (isinstance(src, dict) and src.get("text") and src.get("where")):
        out.append("No source is given. Name the scripture and the chapter, so the story can be checked.")
    total = sum(map(seconds, scenes))
    if total > 100:
        out.append(f"The story is about {total:.0f} s long. Reels hold attention better at 45 to 90 s.")
    for x in scenes:
        said = str(x.get("say") or "")
        if seconds(x) > 11:
            out.append(f"Scene {x['id']} stays on one picture for about {seconds(x):.0f} s. Split it in two.")
        if re.search(r"\d", said):
            out.append(f"Scene {x['id']}: write numbers as words in \"say\", or the voice may misread them.")
        if s["language"] != "en" and (s.get("voice") or {}).get("name") and re.search(r"[A-Za-z]{2,}", said):
            out.append(f'Scene {x["id"]}: the Hindi voice reads Devanagari best. Put it in "say", and the Roman text in "caption".')
    if len(str(scenes[0].get("say") or "").split()) > 16:
        out.append("The first scene is long. Open with one short line that makes people curious.")
    gone = missing(s, folder)
    if gone:
        out.append(f"No picture yet for scene {', '.join(str(x['id']) for x in gone)}. A draft shows a placeholder.")
    return out


def narrate(s: dict, folder: Path) -> dict:
    """Make narration.wav. Returns its length, and start, end and word times of every scene."""
    import numpy as np

    v, scenes = s["voice"], s["scenes"]
    texts = [str(x.get("say") or "").strip() for x in scenes]
    if v.get("file"):
        sound, spots = voice.recorded_whole(_inside(folder, v["file"]), texts, s["language"], folder, v.get("model") or ("small" if s["language"] == "en" else "large-v3-turbo"))
        voice.save(sound, folder / "narration.wav")
        return {"duration": round(len(sound) / voice.RATE, 3), "scenes": [{"start": a, "end": b, "times": t} for a, b, t in spots]}
    readers = {}
    cache = folder / "voice"
    cache.mkdir(exist_ok=True)
    parts, spots, at, used = [np.zeros(round(LEAD * voice.RATE), dtype=np.float32)], [], 0.0, set()
    for i, (x, text) in enumerate(zip(scenes, texts)):
        lead = LEAD if i == 0 else 0
        if not text:
            sound, times = np.zeros(0, dtype=np.float32), []
            length = x["seconds"]
        else:
            if x.get("recording"):
                sound, times = voice.recorded_scene(_inside(folder, x["recording"]), text)
            else:
                name = x.get("voice") or v["name"]  # a scene may have another voice, for a character who speaks
                reader = readers.setdefault(name, voice.Computer(name, v.get("speed", 0.9), s.get("sayings", {})))
                file = cache / f"{reader.key(text)}.npz"
                if file.is_file():
                    with np.load(file) as d:
                        sound, times = d["sound"], d["times"].tolist()
                else:
                    print(f"Reading scene {x['id']} aloud.", flush=True)
                    sound, times = reader.read(text)
                    np.savez(file, sound=sound, times=np.array(times))
                used.add(file)
            spoken = len(sound) / voice.RATE
            length = max(x.get("seconds") or 0, spoken + x.get("pause", GAP)) + (TAIL if i + 1 == len(scenes) else 0)
        if i + 1 < len(scenes):
            length += scenes[i + 1].get("hush", 0)
        parts += [sound, np.zeros(round(length * voice.RATE) - len(sound), dtype=np.float32)]
        spots.append({"start": round(at, 3), "end": round(at + lead + length, 3), "times": [round(at + lead + t, 3) for t in times],
                      "spoken": round(at + lead + len(sound) / voice.RATE, 3)})
        at += lead + length
    for old in cache.glob("*.npz"):  # readings of older wording
        if old not in used:
            old.unlink()
    sound = np.concatenate(parts)
    voice.save(sound, folder / "narration.wav")
    return {"duration": round(len(sound) / voice.RATE, 3), "scenes": spots}


def timeline(s: dict, told: dict, folder: Path) -> dict:
    """The same kind of plan the editor uses, with scenes in place of the original video."""
    w, h = SIZES[s["format"]]
    style = {**look.DEFAULTS, **(s.get("caption_style") or {})}
    t = {"version": 1, "source": str((folder / "narration.wav").resolve()), "language": s["language"], "format": "original",
         "video": {"duration": told["duration"], "width": w, "height": h, "fps": 30, "has_audio": True},
         "style": s.get("style", "pop"), "caption_style": style, "progress_bar": s.get("progress_bar", False),
         "sound_volume": s.get("sound_volume", 0.5), "caption_sounds": s.get("caption_sounds", "none"), "shade": s.get("shade", True),
         "segments": [], "captions": [], "graphics": [], "transitions": [], "sounds": [], "scenes": []}
    for i, (x, spot) in enumerate(zip(s["scenes"], told["scenes"])):
        a, b, times = spot["start"], spot["end"], spot["times"]
        said = str(x.get("say") or "").strip()
        t["segments"].append({"id": x["id"], "start": a, "end": b, "keep": True, "reason": "scene", "text": said})
        shown = [f"*{w}*" if star else w for w, star in look.marked(str(x.get("caption") or said))]
        if times and shown:
            last = spot.get("spoken") or min(b, times[-1] + 0.6)
            if len(shown) != len(times):  # the caption is written differently from what is said, so follow the voice by position
                n = len(times)
                times = [voice.np.interp(k * n / len(shown), range(n + 1), [*times, last]).round(3).item() for k in range(len(shown))]
            words = [{"start": p, "end": max(q, p + 0.05), "text": w} for p, q, w in zip(times, [*times[1:], last], shown)]
            t["captions"] += _captions(words, len(t["captions"]), style["words"])
        enter = x.get("enter", "fade") if i else "cut"
        if enter not in ("fade", "cut"):
            t["transitions"].append({"after": s["scenes"][i - 1]["id"], "template": enter})
        file = picture(folder, x.get("picture"))
        front = picture(folder, x.get("front"))
        t["scenes"].append({"id": x["id"], "start": a, "end": b, "picture": str(file.resolve()) if isinstance(file, Path) else file,
                            "front": str(front.resolve()) if front else None, "prompt": x.get("prompt", ""), "fade": enter == "fade",
                            "move": x.get("move") or ("in", "left", "out", "right")[i % 4], "focus": x.get("focus", [50, 50]), "layers": x.get("layers", []), "cast": x.get("cast", [])})
        t["sounds"] += [{"sound": n["sound"], "at": round(min(a + n.get("after", 0), told["duration"]), 3), "volume": n.get("volume", 1)} for n in x.get("sounds", [])]
        for g in x.get("graphics", []):
            start = a + g.get("after", 0)
            t["graphics"].append({**{k: v for k, v in g.items() if k not in ("after", "seconds")}, "start": round(start, 3), "end": round(start + g.get("seconds", 3), 3)})
    if (s.get("end_card") or {}).get("text"):
        t["graphics"].append({"type": "end_card", **s["end_card"]})
    if s.get("music"):
        m = s["music"]
        t["music"] = {"file": m if is_pack(m) else str(_inside(folder, m).resolve()), "volume": s.get("music_volume", 0.35),
                      "hush": [[round(p["start"] - x["hush"], 3), p["start"]] for x, p in zip(s["scenes"], told["scenes"]) if x.get("hush")]}
    return t


def build(folder: Path, final: bool) -> dict:
    """story.json to timeline.json. A final video needs every picture."""
    s = read(folder)
    lib = Library()
    problems = check(s, folder, lib)
    if not problems:
        blank = timeline(s, {"duration": 1e4, "scenes": [{"start": i * 100, "end": i * 100 + 100, "times": []} for i in range(len(s["scenes"]))]}, folder)
        problems = look.check(blank) + check_effects(blank, lib)
        for i, g in enumerate(blank["graphics"], 1):
            problems += check_graphic(g, i)
    if final and missing(s, folder):
        problems.append(f"These scenes have no picture: {', '.join(str(x['id']) for x in missing(s, folder))}. Add them, or make a draft with --draft.")
    if problems:
        raise PotatoError("story.json has problems:\n- " + "\n- ".join(problems))
    t = timeline(s, narrate(s, folder), folder)
    (folder / "timeline.json").write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")
    return t


def read(folder: Path) -> dict:
    p = folder / "story.json"
    if not p.is_file():
        raise PotatoError(f"{p} does not exist. Run: potatocut story new \"TITLE\"")
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as e:
        raise PotatoError(f"{p} is not valid JSON: {e}") from e
