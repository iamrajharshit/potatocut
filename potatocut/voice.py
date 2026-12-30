"""The narrator of a story: the user's own recording, or a free computer voice that runs on the processor.

Every way in gives the same result: 48 kHz mono sound, and for each scene its length and word times.
"""
import hashlib
import os
import re
import urllib.request
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np

from .media import PotatoError, tool

RATE = 48000
# Kokoro 82M, Apache 2.0. name: (voice, speech language)
VOICES = {
    "hindi-man": ("hm_omega", "hi"), "hindi-man-2": ("hm_psi", "hi"),
    "hindi-woman": ("hf_alpha", "hi"), "hindi-woman-2": ("hf_beta", "hi"),
    "english-man": ("am_michael", "en-us"), "english-woman": ("af_heart", "en-us"),
}
FROM = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
FILES = {
    "kokoro-v1.0.onnx": "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}
SHORTEST = 4
LONGEST = 160  # letters read in one go; the voice stumbles on longer text


def models() -> Path:
    """The voice files. Downloaded once, about 350 MB."""
    folder = Path(os.environ.get("POTATOCUT_MODELS") or "models") / "kokoro"
    folder.mkdir(parents=True, exist_ok=True)
    for name, want in FILES.items():
        target = folder / name
        if target.is_file():
            continue
        print(f"Downloading the voice ({name}). This happens once.", flush=True)
        part, digest = folder / (name + ".part"), hashlib.sha256()
        try:
            with urllib.request.urlopen(FROM + name, timeout=60) as r, part.open("wb") as f:
                while block := r.read(1 << 20):
                    digest.update(block)
                    f.write(block)
        except OSError as e:
            raise PotatoError(f"The voice could not be downloaded: {e}") from e
        if digest.hexdigest() != want:
            part.unlink()
            raise PotatoError("The voice file arrived damaged. Try again.")
        part.replace(target)
    return folder


def phrases(text: str) -> list[str]:
    """Pieces between punctuation marks, each read on its own so its start time is exact.

    Very short pieces join their neighbour, because the voice mumbles when it has only two or three words."""
    out = []
    for p in re.findall(r"[^.!?।,;:…—]+[.!?।,;:…—\"'”’)]*\s*", text):
        words = p.split()
        while words:
            n = len(words)
            while n > 1 and len(" ".join(words[:n])) > LONGEST:
                n -= 1
            out.append(" ".join(words[:n]))
            words = words[n:]
    out = [p for p in out if re.search(r"\w", p)]
    i = 0
    while i < len(out) and len(out) > 1:
        if len(out[i].split()) >= SHORTEST:
            i += 1
            continue
        k = i if i + 1 < len(out) else i - 1  # with the next piece, or the one before when it is last
        if len(out[k]) + len(out[k + 1]) > LONGEST:
            i += 1
            continue
        out[k:k + 2] = [out[k] + " " + out[k + 1]]
        i = k
    return out


def rest(phrase: str) -> float:
    """Seconds of silence after a phrase."""
    end = phrase.rstrip("\"'”’) ")[-1:]
    return 0.42 if end in ".!?।…" else 0.2 if end in ",;:—" else 0.05


def trim(sound: np.ndarray, rate: int) -> np.ndarray:
    loud = np.flatnonzero(np.abs(sound) > 0.012 * max(1e-6, np.abs(sound).max()) + 1e-4)
    if not len(loud):
        return sound[:0]
    pad = round(0.03 * rate)
    return sound[max(0, loud[0] - pad):loud[-1] + pad * 2]


def replace(text: str, sayings: dict) -> str:
    """The text as it should be pronounced."""
    for word, sound in sayings.items():
        text = re.sub(rf"(?<![\w\u0900-\u097F]){re.escape(word)}(?![\w\u0900-\u097F])", lambda m: sound, text)
    return text


def names() -> dict:
    """Every computer voice: the storytellers, which take directions, and the small quick ones."""
    from . import storyteller

    return {**storyteller.VOICES, **VOICES}


def reader(name: str, speed: float, sayings: dict, deeper: float = 0):
    from . import storyteller

    return storyteller.Storyteller(name, speed, sayings, deeper) if name in storyteller.VOICES else Computer(name, speed, sayings)


def spread(words: list[str], start: float, end: float) -> list[float]:
    """Start time of each word, giving longer words more time."""
    total = sum(len(w) + 1 for w in words) or 1
    out, t = [], start
    for w in words:
        out.append(round(t, 3))
        t += (end - start) * (len(w) + 1) / total
    return out


class Computer:
    """Kokoro. Loaded only when a scene has to be read again."""

    def __init__(self, name: str, speed: float, sayings: dict):
        self.voice, self.lang = VOICES[name]
        self.speed, self.sayings, self.engine = speed, sayings, None

    def key(self, text: str, tone: str = "") -> str:
        return hashlib.sha1(repr((self.voice, self.speed, phrases(self._spoken(text)), 1)).encode()).hexdigest()[:16]

    def _spoken(self, text: str) -> str:
        return replace(text, self.sayings)

    def read(self, text: str, tone: str = "") -> tuple[np.ndarray, list[float]]:
        """Sound, and the start time of every word as written."""
        if not self.engine:
            try:
                from kokoro_onnx import Kokoro
            except ImportError as e:
                raise PotatoError("The computer voice is not installed. Run scripts/setup.ps1 again, or use your own recording.") from e
            folder = models()
            self.engine = Kokoro(str(folder / "kokoro-v1.0.onnx"), str(folder / "voices-v1.0.bin"))
        parts, times, at = [], [], 0.0
        for p in phrases(text):
            sound, rate = self.engine.create(self._spoken(p), voice=self.voice, lang=self.lang, speed=self.speed)
            sound = _resample(trim(np.asarray(sound, dtype=np.float32), rate), rate)
            gap = np.zeros(round(rest(p) * RATE), dtype=np.float32)
            times += spread(p.split(), at + 0.03, at + len(sound) / RATE)
            parts += [sound, gap]
            at += (len(sound) + len(gap)) / RATE
        return np.concatenate(parts[:-1]) if parts else np.zeros(0, dtype=np.float32), times


def _resample(x: np.ndarray, rate: int) -> np.ndarray:
    """24 kHz to 48 kHz, by adding empty high frequencies."""
    if rate == RATE or not len(x):
        return x
    n = round(len(x) * RATE / rate)
    f = np.fft.rfft(x)
    wide = np.zeros(n // 2 + 1, dtype=complex)
    wide[:min(len(f), len(wide))] = f[:len(wide)]
    return (np.fft.irfft(wide, n) * n / len(x)).astype(np.float32)


def load(file: Path) -> np.ndarray:
    raw = run_raw(file, RATE, 1)
    if not len(raw):
        raise PotatoError(f"{file.name} has no sound in it.")
    return raw


def run_raw(file: Path, rate: int, channels: int) -> np.ndarray:
    import subprocess

    p = subprocess.run([tool("ffmpeg"), "-v", "error", "-i", str(file), "-vn", "-ac", str(channels), "-ar", str(rate), "-f", "f32le", "-"], capture_output=True)
    if p.returncode:
        raise PotatoError(f"{file.name} could not be read as sound:\n{p.stderr.decode(errors='replace')[-500:]}")
    return np.frombuffer(p.stdout, dtype=np.float32).copy()


def recorded_scene(file: Path, text: str) -> tuple[np.ndarray, list[float]]:
    """One recording per scene. Silence at both ends goes; words are shared out over the spoken parts."""
    from .transcribe import speech_regions

    sound = load(file)
    regions = speech_regions(_resample_down(sound))
    if not regions:
        raise PotatoError(f"No speech was found in {file.name}.")
    a, b = max(0, regions[0][0] - 0.05), regions[-1][1] + 0.1
    regions = [(x - a, y - a) for x, y in regions]
    return sound[round(a * RATE):round(b * RATE)], over_regions(text.split(), regions)


def _resample_down(x: np.ndarray) -> np.ndarray:
    n = len(x) // 3 * 3
    return x[:n].reshape(-1, 3).mean(1).astype(np.float32)


def over_regions(words: list[str], regions: list[tuple[float, float]]) -> list[float]:
    """Share words over the stretches of speech, so no word starts inside a pause."""
    speech = sum(b - a for a, b in regions)
    out = []
    for t in spread(words, 0, speech):
        for a, b in regions:
            if t < b - a - 1e-6:
                break
            t -= b - a
        else:
            t = b - a
        out.append(round(a + t, 3))
    return out


def recorded_whole(file: Path, texts: list[str], language: str, work: Path, model: str) -> tuple[np.ndarray, list[tuple[float, float, list[float]]]]:
    """One recording of the whole story. Finds each scene in it by listening for its words."""
    from .media import extract_audio
    from .transcribe import transcribe

    wav = work / "narration-16k.wav"
    extract_audio(file, wav)
    print("Listening to your narration to find each scene in it.", flush=True)
    heard = [w for r in transcribe(wav, language, model)["regions"] for w in r["words"]]
    if not heard:
        raise PotatoError(f"No speech was found in {file.name}.")
    sound = load(file)
    return sound, match(texts, heard, len(sound) / RATE)


def match(texts: list[str], heard: list[dict], length: float) -> list[tuple[float, float, list[float]]]:
    """Line the script up with what was heard. Returns (start, end, word times) per scene, all in the recording's time."""
    from .plan import norm

    script = "".join(norm(w) for t in texts for w in t.split())
    said, when = "", []
    for w in heard:
        k = norm(w["text"])
        said += k
        when += [w["start"] + (w["end"] - w["start"]) * i / max(1, len(k)) for i in range(len(k))]
    # Letters, not words: speech models often split or spell a Hindi word differently.
    pairs = [(b.a + i, when[b.b + i]) for b in SequenceMatcher(None, script, said, autojunk=False).get_matching_blocks() for i in range(b.size) if b.size > 1]
    if len(pairs) < 0.4 * max(1, len(script)):
        raise PotatoError("The recording does not match the script. Read the script as written, or change the script to what you said.")
    xs, ys = zip(*([(-1, heard[0]["start"])] + pairs + [(len(script), heard[-1]["end"])]))
    at, scenes = 0, []
    for t in texts:
        times = []
        for w in t.split():
            times.append(round(float(np.interp(at, xs, ys)), 3))
            at += len(norm(w))
        scenes.append([times, float(np.interp(at - 1, xs, ys))])
    out, start = [], 0.0
    for i, (times, last) in enumerate(scenes):
        end = length if i + 1 == len(scenes) else (last + scenes[i + 1][0][0]) / 2 if scenes[i + 1][0] else last
        out.append((round(start, 3), round(max(end, start + 0.1), 3), times))
        start = max(end, start + 0.1)
    return out


def save(sound: np.ndarray, out: Path) -> None:
    import wave

    with wave.open(str(out), "wb") as f:
        f.setnchannels(1), f.setsampwidth(2), f.setframerate(RATE)
        f.writeframes((np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes())
