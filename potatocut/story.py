"""Story mode: story.json (script, source, scenes and pictures) becomes a narrated video.

story.json is the only file to edit. The narration and timeline.json are made again from it at every render.
"""
import hashlib
import json
import re
from pathlib import Path

from . import captions as look
from . import director, motion, storyteller, voice
from .media import PotatoError
from .packs import Library
from .plan import _captions, check_effects, check_graphic, norm

SIZES = {"reel": (1080, 1920), "wide": (1920, 1080), "square": (1080, 1080)}
MOVES = ("in", "out", "left", "right", "up", "down", "still")
PICTURES = (".jpg", ".jpeg", ".png", ".webp", ".svg")
CLIPS = (".mp4", ".mov", ".webm", ".mkv")
SOUNDS = (".wav", ".mp3", ".ogg", ".m4a", ".flac", ".aac", ".opus")
LEAD, TAIL, GAP, FADE = 0.35, 0.8, 0.45, 0.6
WORDS_PER_SECOND = 2.3  # Hindi read calmly
KEYS = {"camera", "version", "title", "language", "format", "source", "voice", "voices", "sayings", "music", "music_volume", "style", "caption_style",
        "caption_sounds", "sound_volume", "shade", "progress_bar", "scenes", "end_card", "notes"}
LINE_KEYS = {"text", "by", "voice", "tone", "pause"}
SCENE_KEYS = {"music", "id", "say", "lines", "tone", "caption", "picture", "cast", "front", "prompt", "move", "focus", "layers", "shots", "speaker", "mood", "moment", "flash", "enter", "sounds", "graphics", "seconds",
              "pause", "hush", "recording", "voice", "origin", "notes"}


def new(title: str, language: str, shape: str) -> dict:
    return {
        "version": 1, "title": title, "language": language, "format": shape,
        "source": {"text": "", "where": "", "retelling": ""},
        "voice": {"name": ("english-" if language == "en" else "hindi-") + ("vikram" if storyteller.available() else "man"), "speed": 0.95}, "sayings": {},
        "music": "basic/tanpura", "music_volume": 0.35, "style": "pop", "caption_style": {"words": 4}, "scenes": [
            {"id": 1, "say": "", "picture": "", "prompt": "", "move": "in", "origin": ""}],
        "end_card": {"text": "", "sub": ""},
    }


ACT_KEYS = {"do", "start", "seconds", "to", "size", "height", "strength", "until", "mood", "tear"}
SHOT_KEYS = {"at", "view", "zoom", "on", "cut", "seconds", "drift", "shake"}


def cue(when, words: list[str], times: list[float]) -> float:
    """A moment in the scene: seconds, or a spoken word such as "पर्वत" (the second one is "पर्वत#2"), with "+0.5" to wait a little."""
    if not isinstance(when, str):
        return when
    m = re.fullmatch(r"(.+?)(?:#(\d+))?(?:([+-][\d.]+))?", when.strip())
    hits = [i for i, w in enumerate(words) if norm(w) == norm(m[1])]
    n = int(m[2] or 1) - 1
    if not norm(m[1]) or n >= len(hits):
        raise PotatoError(f'the word "{when}" is not in "say".')
    return round(max(0.0, times[hits[n]] + float(m[3] or 0)), 3)


def prepare(s: dict) -> dict:
    """A scene with "lines" gets its "say" from them, so the rest of the story works the same."""
    for x in s.get("scenes", []) if isinstance(s.get("scenes"), list) else []:
        if isinstance(x, dict) and isinstance(x.get("lines"), list) and all(isinstance(n, dict) for n in x["lines"]):
            x["say"] = " ".join(str(n.get("text") or "").strip() for n in x["lines"])
    return s


def delivery(x: dict) -> list[dict]:
    """The lines of a scene, each with its tone."""
    said = str(x.get("say") or "").strip()
    tone = x.get("tone") or storyteller.FROM_MOOD[x.get("mood") or (director.feel(said) if x.get("cast") else "calm")]
    return [{**n, "text": str(n["text"]).strip(), "tone": n.get("tone") or tone} for n in x.get("lines") or [{"text": said}]]


def check_lines(x: dict, cast: list, voices: dict) -> list[str]:
    lines = x.get("lines")
    if lines is None:
        return []
    if not isinstance(lines, list) or not lines or not all(isinstance(n, dict) for n in lines):
        return ['lines must be a list such as [{"text": "..."}, {"text": "...", "by": "pack/name", "tone": "tense"}].']
    bad = []
    for i, n in enumerate(lines, 1):
        bad += [f'line {i}: "{k}" is not a line setting.' for k in n if k not in LINE_KEYS]
        if not voice.phrases(str(n.get("text") or "")):
            bad.append(f"line {i}: text has no words in it.")
        if n.get("by") and n["by"] not in cast and n["by"] not in voices:
            bad.append(f"line {i}: by must be one of the cast of the scene, or a name in voices.")
        if n.get("voice") and n["voice"] not in voice.names():
            bad.append(f"line {i}: voice must be one of {', '.join(voice.names())}.")
        if n.get("tone", "narrate") not in storyteller.TONES:
            bad.append(f"line {i}: tone must be {', '.join(storyteller.TONES)}.")
        if not _num(n.get("pause", 0), 0, 4):
            bad.append(f"line {i}: pause is 0 to 4 seconds.")
    return bad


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
    prepare(s)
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
    elif v["name"] not in voice.names():
        bad.append(f"voice: name must be one of {', '.join(voice.names())}.")
    if not num(v.get("speed", 0.9), 0.6, 1.4):
        bad.append("voice: speed must be a number from 0.6 to 1.4.")
    voices = s.get("voices", {})
    if not isinstance(voices, dict) or not all(isinstance(c, dict) and set(c) <= {"name", "deeper"} and c.get("name", v.get("name")) in voice.names() and num(c.get("deeper", 0), -8, 8) for c in voices.values()):
        bad.append('voices must look like {"pack/name": {"name": "hindi-storyteller-woman", "deeper": -2}}. deeper is -8 (small) to 8 (huge).')
        voices = {}
    if not isinstance(s.get("sayings", {}), dict):
        bad.append('sayings must look like {"written word": "how to say it"}.')
    if s.get("camera", "cuts") not in ("cuts", "calm"):
        bad.append("camera must be cuts (a new shot for every phrase) or calm (slow glides).")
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
        if x.get("voice") and x["voice"] not in voice.names():
            bad.append(f"{at}: voice must be one of {', '.join(voice.names())}.")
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
        tune = x.get("music")
        if tune is not None:
            tune = {"song": tune} if isinstance(tune, str) else tune
            if not isinstance(tune, dict) or not isinstance(tune.get("song"), str) or set(tune) - {"song", "from", "after"} or not num(tune.get("from", 0), 0, 600) or not s.get("music"):
                bad.append(f'{at}: music is a song, or {{"song": "my-pack/drums", "from": 20, "after": "word"}}, where from is a second of the song. The story needs its own music too.')
            else:
                bad += [f"{at}: music: {p}" for p in check_time(tune.get("after", 0), said)]
                if is_pack(tune["song"]):
                    found(f"{at}: music", lib.sound, tune["song"])
                elif not _inside(folder, tune["song"]).is_file():
                    bad.append(f"{at}: music: {tune['song']} was not found.")
        cast = x.get("cast", [])
        if not isinstance(cast, list) or len(cast) > 12:
            bad.append(f"{at}: cast must be a list of up to 12 characters or things.")
            cast = []
        for c in cast:
            tpl = found(at, lib.template, c.get("who"), "figure") if isinstance(c, dict) else bad.append(f'{at}: each one in cast looks like {{"who": "pack/name", "at": [50, 64]}}.')
            if not tpl:
                continue
            who, spot = f"{at}: {c['who']}", c.get("at")
            bad += [f'{who}: "{k}" is not a cast setting.' for k in c if k not in ("who", "pose", "at", "size", "flip", "enter", "after", "colors", "acts", "called", "mood")]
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
            faces = (tpl.data.get("rig") or {}).get("moods") or {}
            for m in [c.get("mood")] + [a.get("mood") for a in c.get("acts", []) if isinstance(a, dict)]:
                if m is not None and m not in tuple(faces):
                    bad.append(f"{who}: its face cannot be {m!r}. It can be: {', '.join(faces) or 'nothing, it has one face'}.")
            paint = c.get("colors") or {}
            if not isinstance(paint, dict) or not all(k in tpl.data.get("colors", {}) and re.fullmatch(r"#[0-9a-fA-F]{6}", str(v)) for k, v in paint.items()):
                bad.append(f"{who}: colors can change {', '.join(tpl.data.get('colors', {})) or 'nothing'}, each to a colour like #c0392b.")
            if not (isinstance(c.get("called", []), list) and all(isinstance(n, str) for n in c.get("called", []))):
                bad.append(f'{who}: called is a list of the names used in the script, such as ["कृष्ण", "कान्हा"].')
            bad += [f"{who}: {p}" for p in check_acts(c.get("acts", []), said, tpl)]
        bad += [f"{at}: {p}" for p in check_shots(x.get("shots", []), said, cast)]
        for when in x.get("flash", []) if isinstance(x.get("flash", []), list) else [None]:
            bad += [f"{at}: flash: {p}" for p in check_time(when, said)]
        bad += [f"{at}: {p}" for p in check_lines(x, [c.get("who") for c in cast if isinstance(c, dict)], voices)]
        if x.get("tone", "narrate") not in storyteller.TONES:
            bad.append(f"{at}: tone must be {', '.join(storyteller.TONES)}.")
        if x.get("lines") and x.get("recording"):
            bad.append(f"{at}: use lines or a recording, not both.")
        if x.get("mood", "calm") not in director.MOODS:
            bad.append(f"{at}: mood must be {', '.join(director.MOODS)}.")
        if "moment" in x:
            bad += [f"{at}: moment: {p}" for p in check_time(x["moment"], said)]
        if x.get("speaker") and (not said or x["speaker"] not in [c.get("who") for c in cast if isinstance(c, dict)]):
            bad.append(f"{at}: speaker must be one of the cast, in a scene where something is said.")
        for n in x.get("sounds", []) + x.get("graphics", []):
            if isinstance(n, dict) and isinstance(n.get("after"), str):
                bad += [f"{at}: after: {p}" for p in check_time(n["after"], said)]
        enter = x.get("enter", "fade")
        if enter not in ("fade", "cut"):
            found(f"{at}: enter", lib.template, enter, "transition")
        for n in x.get("sounds", []):
            if not isinstance(n, dict) or not (isinstance(n.get("after"), str) or num(n.get("after", 0), 0, 60)) or not num(n.get("volume", 1), 0, 2):
                bad.append(f'{at}: a sound looks like {{"sound": "basic/ding", "after": 0.5, "volume": 0.8}}.')
            else:
                found(at, lib.sound, n.get("sound"))
        for g in x.get("graphics", []):
            if not isinstance(g, dict) or not (isinstance(g.get("after"), str) or num(g.get("after", 0), 0, 60)) or not num(g.get("seconds", 3), 0.8, 30):
                bad.append(f'{at}: a graphic needs "after" and "seconds" as numbers.')
    return bad


def _num(x, lo, hi) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and lo <= x <= hi


def check_time(when, said: str) -> list[str]:
    if isinstance(when, str):
        try:
            cue(when, said.split(), [0.0] * len(said.split()))
            return []
        except PotatoError as e:
            return [str(e)]
    return [] if _num(when, 0, 60) else ["a time must be seconds from the start of the scene, or a word from \"say\"."]


def _spot(v) -> bool:
    return isinstance(v, list) and len(v) == 2 and all(_num(n, -60, 160) for n in v)


def check_acts(acts, said: str, tpl) -> list[str]:
    if not isinstance(acts, list) or len(acts) > 20 or not all(isinstance(a, dict) for a in acts):
        return ['acts must be a list such as [{"do": "walk", "to": [60, 64], "start": 0, "seconds": 2}].']
    bad, known = [], motion.OURS + tuple(p for p in tpl.actions())
    for i, a in enumerate(acts, 1):
        at = f"act {i}"
        bad += [f'{at}: "{k}" is not an act setting.' for k in a if k not in ACT_KEYS]
        if a.get("do") not in known:
            bad.append(f"{at}: do must be one of {', '.join(known)}.")
        bad += [f"{at}: {p}" for p in check_time(a.get("start", 0), said)]
        if not _num(a.get("seconds", 1), 0.1, 60):
            bad.append(f"{at}: seconds must be a number from 0.1 to 60.")
        if "until" in a:
            bad += [f"{at}: until: {p}" for p in check_time(a["until"], said)]
        if a.get("do") in motion.TRAVEL and not _spot(a.get("to")):
            bad.append(f'{at}: {a["do"]} needs "to", such as [60, 64].')
        if not isinstance(a.get("tear", False), bool):
            bad.append(f"{at}: tear is true or false.")
        if a.get("do") == "grow" and not _num(a.get("size"), 5, 600):
            bad.append(f'{at}: grow needs "size" in percent.')
        if not _num(a.get("height", 12), 0, 100) or not _num(a.get("strength", 1), 0, 5):
            bad.append(f"{at}: height is 0 to 100 and strength 0 to 5.")
    return bad


def check_shots(shots, said: str, cast: list) -> list[str]:
    if not isinstance(shots, list) or len(shots) > 12 or not all(isinstance(s, dict) for s in shots):
        return ['shots must be a list such as [{"at": 0, "view": "wide"}, {"at": 2, "view": "close", "on": 1}].']
    bad = []
    for i, s in enumerate(shots, 1):
        at = f"shot {i}"
        bad += [f'{at}: "{k}" is not a shot setting.' for k in s if k not in SHOT_KEYS]
        bad += [f"{at}: {p}" for p in check_time(s.get("at", 0), said)]
        if s.get("view", "wide") not in motion.VIEWS or not _num(s.get("zoom", 100), 100, 400):
            bad.append(f"{at}: view must be {', '.join(motion.VIEWS)}, or give zoom from 100 to 400.")
        on = s.get("on")
        if on is not None and not _spot(on) and not (_num(on, 1, len(cast)) and isinstance(on, int)):
            bad.append(f"{at}: on is a place such as [50, 40], or the number of someone in cast (1 is the first).")
        if not _num(s.get("seconds", 1.2), 0.1, 20) or not _num(s.get("drift", 0), 0, 20) or not _num(s.get("shake", 0), 0, 5) or not isinstance(s.get("cut", False), bool):
            bad.append(f"{at}: seconds is 0.1 to 20, drift 0 to 20, shake 0 to 5, and cut true or false.")
    return bad


def advice(s: dict, folder: Path, lib: Library | None = None) -> list[str]:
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
        place = picture(folder, x.get("picture"))
        if isinstance(place, str) and x.get("cast"):
            lib = lib or Library()
            ground = lib.template(place, "scene").ground(s["format"] == "wide")
            for c in x["cast"] if ground else []:
                # Only people and animals that take poses must stand on the ground. A cloud or a hill may be in the air.
                # Someone drawn very large is near the camera, so their feet may be lower.
                if len(lib.template(c["who"], "figure").data["poses"]) > 1 and c.get("size", 100) < 160 and not ground[0] - 1 <= c["at"][1] <= ground[1] + 1:
                    out.append(f"Scene {x['id']}: {c['who']} stands at {c['at'][1]}%, but the ground of {place} is from {ground[0]}% to {ground[1]}%.")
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
    cache = folder / "voice"
    cache.mkdir(exist_ok=True)
    aloud, storytelling = read_aloud(s, texts, cache)
    parts, spots, at = [np.zeros(round(LEAD * voice.RATE), dtype=np.float32)], [], 0.0
    for i, (x, text) in enumerate(zip(scenes, texts)):
        lead, flows = LEAD if i == 0 else 0, False
        if not text:
            sound, times = np.zeros(0, dtype=np.float32), []
            length = x["seconds"]
        else:
            sound, times, flows = (*voice.recorded_scene(_inside(folder, x["recording"]), text), False) if x.get("recording") else aloud[i]
            spoken = len(sound) / voice.RATE
            length = max(x.get("seconds") or 0, spoken + (0 if flows else x.get("pause", GAP))) + (TAIL if i + 1 == len(scenes) else 0)
        if i + 1 < len(scenes):
            length += scenes[i + 1].get("hush", 0)
        parts += [sound, np.zeros(round(length * voice.RATE) - len(sound), dtype=np.float32)]
        spots.append({"start": round(at, 3), "end": round(at + lead + length, 3), "times": [round(at + lead + t, 3) for t in times],
                      "spoken": round(at + lead + len(sound) / voice.RATE, 3)})
        at += lead + length
    sound = np.concatenate(parts)
    if storytelling and not any(x.get("recording") for x in scenes):
        sound = storyteller.room(sound, voice.RATE)
    voice.save(sound, folder / "narration.wav")
    return {"duration": round(len(sound) / voice.RATE, 3), "scenes": spots}


def read_aloud(s: dict, texts: list[str], cache: Path) -> tuple[dict, bool]:
    """Read every scene without a recording. {scene: (sound, word times, whether the next scene goes on in the same flow)}, and whether a storyteller read.

    A storyteller reads lines that follow each other in one flow, also from one scene into the next, as a person would."""
    import numpy as np

    v, scenes, readers, groups = s["voice"], s["scenes"], {}, []
    for i, x in enumerate(scenes):
        if not texts[i] or x.get("recording"):
            continue
        lines = delivery(x)
        for k, line in enumerate(lines):
            who = s.get("voices", {}).get(line.get("by"), {})  # a character may have a voice of its own
            name, deeper = line.get("voice") or who.get("name") or x.get("voice") or v["name"], who.get("deeper", 0)
            if (name, deeper) not in readers:
                readers[name, deeper] = voice.reader(name, v.get("speed", 0.9), s.get("sayings", {}), deeper)
            reader, final = readers[name, deeper], k + 1 == len(lines)
            # The rest after the last line of a scene is the pause of the scene.
            item = {"scene": i, "text": line["text"], "tone": line["tone"], "pause": x.get("pause", line.get("pause")) if final else line.get("pause")}
            last = groups[-1][1][-1] if groups else None
            goes_on = last and groups[-1][0] is reader and hasattr(reader, "tell") and sum(len(n["text"]) for n in groups[-1][1]) + len(item["text"]) < 260  # in longer takes the voice begins to drift
            if goes_on and (last["scene"] == i or last["scene"] == i - 1 and not x.get("hush") and (last["pause"] or 0) <= 0.8 and not scenes[i - 1].get("seconds")):
                groups[-1][1].append(item)
            else:
                groups.append((reader, [item]))
    used, out = set(), {}
    for g, (reader, items) in enumerate(groups):
        name = " ".join(reader.key(n["text"], n["tone"]) + str(n["pause"]) for n in items)
        file = cache / f"{hashlib.sha1(name.encode()).hexdigest()[:16]}.npz"
        used.add(file)
        if file.is_file():
            with np.load(file) as d:
                piece, when, ends = d["sound"], d["times"].tolist(), d["ends"].tolist()
        else:
            a, b = items[0]["scene"] + 1, items[-1]["scene"] + 1
            print(f"Reading scene {a} aloud." if a == b else f"Reading scenes {a} to {b} aloud.", flush=True)
            if hasattr(reader, "tell"):
                piece, when, ends = reader.tell([(n["text"], n["tone"], n["pause"]) for n in items])
            else:
                piece, when = reader.read(items[0]["text"], items[0]["tone"])
                ends = [len(piece) / voice.RATE]
            np.savez(file, sound=piece, times=np.array(when), ends=np.array(ends))
        begin = word = 0
        for k, (n, end) in enumerate(zip(items, ends)):
            i, final = n["scene"], k + 1 == len(items)
            count = len(n["text"].split())
            sound, times, _ = out.get(i, (np.zeros(0, dtype=np.float32), [], False))
            so_far = len(sound) / voice.RATE
            times = times + [round(so_far + max(t - begin, 0), 3) for t in when[word:word + count]]
            part = [sound, piece[round(begin * voice.RATE):None if final else round(end * voice.RATE)]]
            out[i] = (np.concatenate(part), times, not final)
            begin, word = end, word + count
        i = items[-1]["scene"]
        if g + 1 < len(groups) and groups[g + 1][1][0]["scene"] == i:  # another voice speaks in the same scene
            sound, times, _ = out[i]
            rest = items[-1]["pause"] if items[-1]["pause"] is not None else 0.4
            out[i] = (np.concatenate([sound, np.zeros(round(rest * voice.RATE), dtype=np.float32)]), times, False)
    for old in cache.glob("*.npz"):  # readings of older wording
        if old not in used:
            old.unlink()
    return out, any(hasattr(r, "tell") for r in readers.values())


def says(x: dict) -> list:
    """Who says each word of a scene. None is the narrator."""
    if x.get("lines"):
        return [n.get("by") for n in x["lines"] for _ in str(n["text"]).split()]
    return [x.get("speaker")] * len(str(x.get("say") or "").split())


def moves(x: dict, when, times: list[float], spoken: float, length: float) -> tuple[list, list]:
    """The cast and the shots of a scene, with every time in seconds and in order."""
    cast = json.loads(json.dumps(x.get("cast", [])))
    for c in cast:
        acts = [{**a, "start": when(a.get("start", 0)), "seconds": a.get("seconds", 1)} for a in c.get("acts", [])]
        mine = [k for k, who in enumerate(says(x)) if who == c["who"] and k < len(times)]
        if mine:  # the mouth opens on each word, and rests between them
            nexts = [*times[1:], spoken]
            ends = [min(nexts[k] - 0.04, times[k] + 0.45) for k in mine]
            own, stop = [times[k] for k in mine], nexts[mine[-1]]
            busy = any(a["do"] not in motion.OURS or a["do"] in motion.TRAVEL for a in acts) or c.get("pose")
            acts.append({"do": "speak" if busy else "talk", "start": own[0], "seconds": max(0.1, stop - own[0]), "mouth": [[p, max(p + 0.08, q)] for p, q in zip(own, ends)]})
        for a in acts:
            if "until" in a:
                a["until"] = when(a["until"])
        c["acts"] = sorted(acts, key=lambda a: a["start"])
        busy = 0.0
        for a in c["acts"]:  # one journey ends before the next begins
            if a["do"] in motion.TRAVEL:
                a["start"] = max(a["start"], busy)
                busy = a["start"] + a["seconds"]
    shots = sorted(({**s, "at": when(s.get("at", 0)), **({"on": s["on"] - 1} if isinstance(s.get("on"), int) else {})} for s in x.get("shots", [])), key=lambda s: s["at"])
    return cast, shots


def talks(x: dict, cast: list, times: list[float]) -> list[tuple[float, int]]:
    """When each character begins to speak, with their place in the cast."""
    out, last = [], None
    for who, t in zip(says(x), times):
        if who and who != last:
            out += [(t, i) for i, c in enumerate(cast) if c["who"] == who][:1]
        last = who
    return out


def timeline(s: dict, told: dict, folder: Path, lib: Library | None = None) -> dict:
    """The same kind of plan the editor uses, with scenes in place of the original video."""
    w, h = SIZES[s["format"]]
    style = {**look.DEFAULTS, **(s.get("caption_style") or {})}
    t = {"version": 1, "source": str((folder / "narration.wav").resolve()), "language": s["language"], "format": "original",
         "video": {"duration": told["duration"], "width": w, "height": h, "fps": 30, "has_audio": True},
         "style": s.get("style", "pop"), "caption_style": style, "progress_bar": s.get("progress_bar", False),
         "sound_volume": s.get("sound_volume", 0.5), "caption_sounds": s.get("caption_sounds", "none"), "shade": s.get("shade", True),
         "segments": [], "captions": [], "graphics": [], "transitions": [], "sounds": [], "scenes": []}
    songs = []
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
        enter = x.get("enter", "cut" if s.get("camera", "cuts") == "cuts" else "fade") if i else "cut"
        if enter not in ("fade", "cut"):
            t["transitions"].append({"after": s["scenes"][i - 1]["id"], "template": enter})
        file = picture(folder, x.get("picture"))
        front = picture(folder, x.get("front"))
        spoken = said.split()
        inside = [round(p - a, 3) for p in times] if len(times) == len(spoken) else voice.spread(spoken, 0.1, max(0.2, b - a - 0.4))
        when = lambda v: cue(v, spoken, inside)
        cast, shots = moves(x, when, inside, (spot.get("spoken") or b) - a, b - a)
        mood = x.get("mood") or (director.feel(said) if cast else "calm")
        moment = when(x["moment"]) if "moment" in x else None
        if not shots and cast and is_pack(x.get("picture")) and "move" not in x:
            lib = lib or Library()
            fresh = not i or s["scenes"][i - 1].get("picture") != x["picture"]
            kinds = {c["who"]: "kneel" in lib.template(c["who"], "figure").actions() for c in cast}
            told_by, end = talks(x, cast, inside), i + 1 == len(s["scenes"])
            if s.get("camera", "cuts") == "cuts":
                shots = director.cuts(cast, b - a, spoken, inside, told_by, moment, fresh, end, kinds)
            else:
                shots = director.shots(cast, b - a, spoken, inside, mood, told_by, moment, fresh, end, kinds)
        t["scenes"].append({"id": x["id"], "start": a, "end": b, "picture": str(file.resolve()) if isinstance(file, Path) else file,
                            "front": str(front.resolve()) if front else None, "prompt": x.get("prompt", ""), "fade": enter == "fade",
                            "move": x.get("move") or ("in", "left", "out", "right")[i % 4], "focus": x.get("focus", [50, 50]), "layers": x.get("layers", []), "cast": cast, "shots": shots, "mood": mood, "moment": moment,
                            "flash": [when(f) for f in x.get("flash", [])]})
        if x.get("music"):
            tune = {"song": x["music"]} if isinstance(x["music"], str) else x["music"]
            songs.append({"file": tune["song"] if is_pack(tune["song"]) else str(_inside(folder, tune["song"]).resolve()), "from": tune.get("from", 0), "start": round(a + when(tune.get("after", 0)), 3)})
        t["sounds"] += [{"sound": n["sound"], "at": round(min(a + when(n.get("after", 0)), told["duration"]), 3), "volume": n.get("volume", 1)} for n in x.get("sounds", [])]
        for g in x.get("graphics", []):
            start = a + when(g.get("after", 0))
            t["graphics"].append({**{k: v for k, v in g.items() if k not in ("after", "seconds")}, "start": round(start, 3), "end": round(start + g.get("seconds", 3), 3)})
    if (s.get("end_card") or {}).get("text"):
        t["graphics"].append({"type": "end_card", **s["end_card"]})
    if s.get("music"):
        m = s["music"]
        t["music"] = {"file": m if is_pack(m) else str(_inside(folder, m).resolve()), "volume": s.get("music_volume", 0.35), "changes": songs,
                      "hush": [[round(p["start"] - x["hush"], 3), p["start"]] for x, p in zip(s["scenes"], told["scenes"]) if x.get("hush")]}
    return t


def build(folder: Path, final: bool) -> dict:
    """story.json to timeline.json. A final video needs every picture."""
    s = read(folder)
    lib = Library()
    problems = check(s, folder, lib)
    if not problems:
        blank = timeline(s, {"duration": 1e4, "scenes": [{"start": i * 100, "end": i * 100 + 100, "times": []} for i in range(len(s["scenes"]))]}, folder, lib)
        problems = look.check(blank) + check_effects(blank, lib)
        for i, g in enumerate(blank["graphics"], 1):
            problems += check_graphic(g, i)
    if final and missing(s, folder):
        problems.append(f"These scenes have no picture: {', '.join(str(x['id']) for x in missing(s, folder))}. Add them, or make a draft with --draft.")
    if problems:
        raise PotatoError("story.json has problems:\n- " + "\n- ".join(problems))
    t = timeline(s, narrate(s, folder), folder, lib)
    (folder / "timeline.json").write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")
    return t


def read(folder: Path) -> dict:
    p = folder / "story.json"
    if not p.is_file():
        raise PotatoError(f"{p} does not exist. Run: potatocut story new \"TITLE\"")
    try:
        return prepare(json.loads(p.read_text(encoding="utf-8-sig")))
    except json.JSONDecodeError as e:
        raise PotatoError(f"{p} is not valid JSON: {e}") from e
