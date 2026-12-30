"""The storyteller: a computer voice that takes directions, such as tense, tender or whispered.

It uses ZONOS3-Mini by Zyphra (Apache 2.0), a separate program that runs on the processor and needs about 2 GB of memory.
Lines that belong together are read in one flow, listened to by the speech recognizer and read again when a word came out wrong."""
import atexit
import hashlib
import json
import os
import platform
import re
import signal
import socket
import subprocess
import sys
import time
import unicodedata
import urllib.request
import zipfile
from pathlib import Path

import numpy as np

from .media import PotatoError, tool

OWN = 44100
MODEL = "https://huggingface.co/Zyphra/ZONOS3-Mini/resolve/{rev}/gguf/"
REVISION = "8843977b1f3340c2bd8d7082692809ad5189e33c"
FILES = {  # name: sha256
    "backbone-ptq-edit.gguf": "7e23d261e2cef3cbbbaa33f43fbe683acb393a157ac672f2de04858aef21011f",
    "zac-keep2.gguf": "834e5b70b88294afc3c702a478487e0664dcc6b574c16fc6167d72444aabeafd",
    "steer.gguf": "6e8e3f86e89a09801ce083b9286f43263ec696acfaff72e25aca537aa9efa90c",
    "voices/Hindi/Ananya_hi_F_1.codes.npy": "85288fd646bb836b2424faad617d13f311c4ce129a48d7f9577bbfe29df9aa5b",
    "voices/Hindi/Ananya_hi_F_1.embedding.npy": "f7acf756273d86131de701d51b25a7e0b3323d724b7e98a0c890fcf176f85a14",
    "voices/Hindi/Ananya_hi_F_1.wav": "4c0417c4f1a76d3290281c932a35b5b25b8e4cfe9acb328e24abf68b7f232840",
    "voices/Hindi/Arjun_hi_M_1.codes.npy": "dec52799002595008cf710381b5eb5f2acf0edd82fb28636c1bbef4aba9df618",
    "voices/Hindi/Arjun_hi_M_1.embedding.npy": "9cb0eb4cc81b79acadedb173e1fbbc0203bf71ea9ae66e56bd76393386f25815",
    "voices/Hindi/Arjun_hi_M_1.wav": "760b13421993d4d453cf9c3ce789da2425922c54a483a1e1d2daff3a226a6043",
    "voices/English/Imogen_en-British_F_1.codes.npy": "c906f6c405c9078607fe9c54cf1b71ef0e112839490499e34bf8791ed1ad7e86",
    "voices/English/Imogen_en-British_F_1.embedding.npy": "683424b91faeade48c8a92e05e1c3679366abbba443ef62eccba8dc40de48e9e",
    "voices/English/Imogen_en-British_F_1.wav": "dde4691a6ccd95f4928fbbc4e2d49089824b264575bc0bf0ac4986dd2f8082c5",
    "voices/English/Rupert_en-British_M_1.codes.npy": "abf42171c7402fea5888ec350a50b64fd78777e44d7caf665c04e4e2b629fc79",
    "voices/English/Rupert_en-British_M_1.embedding.npy": "0c68e699376dbafdc1ab0fadc133f48e7df9cb33b3a7b80b05f42c5c0aad8fa7",
    "voices/English/Rupert_en-British_M_1.wav": "3743b94cfc35c004fb5c2bcc9c2a537b605e3e15d4677e2b5b811bc18d95151e",
}
# The program itself, built from its public source by .github/workflows/storyteller.yml. system: sha256
PROGRAM = "https://github.com/iamrajharshit/potatocut/releases/download/storyteller-1/"
PROGRAMS: dict[str, str] = {}
# Voices made for PotatoCut. No person has them: they were invented from a written description, and each is a small file of codes in this folder.
# name: (who, usual pitch in Hz). Each speaks Hindi and English, as hindi-vikram and english-vikram.
OWN_VOICES = {
    "vikram": ("a man, very deep and commanding", 105), "rahas": ("a man, low and dark", 100), "kabir": ("a young man, warm and friendly", 118),
    "dada": ("an older man, deep and warm", 103), "baba": ("an old man, slow and heavy", 140), "josh": ("a young man, high and quick", 230),
    "amma": ("a woman, warm", 240), "tara": ("a young woman, high and lively", 350),
}
VOICE_FOLDER = Path(__file__).with_name("voices")
# name: (voice file, speech language)
VOICES = {
    "hindi-storyteller": ("Hindi/Arjun_hi_M_1", "hi"), "hindi-storyteller-woman": ("Hindi/Ananya_hi_F_1", "hi"),
    "english-storyteller": ("English/Rupert_en-British_M_1", "en_gb"), "english-storyteller-woman": ("English/Imogen_en-British_F_1", "en_gb"),
    **{f"{speech}-{who}": (who, code) for who in OWN_VOICES for speech, code in (("hindi", "hi"), ("english", "en_us"))},
}
# How a line is said: (pace in letters-as-bytes a second, directions for the voice, loudness in dB, pause after it as a factor,
# how far the tune should swing in semitones, how much higher or lower it lies).
# The doses are small on purpose. At twice these the voice starts to act too much, and to swallow words.
TONES = {
    "narrate": (20, {"expressive.expressive": 1.0}, 0, 1.0, 5.5, 0),
    "warm": (20, {"emotions.serene": 1.5, "expressive.expressive": 1.0}, -0.5, 1.15, 5.5, 0),
    "tender": (18, {"emotions.serene": 2.0, "emotions.adoring": 0.7}, -1.5, 1.3, 5, -1),
    "sad": (17, {"emotions.sad": 1.2}, -1.5, 1.4, 4.5, -1.5),
    "tense": (24, {"mood.arousal": 1.5, "expressive.expressive": 1.0}, 0.5, 0.8, 6, 1.5),
    "fear": (23, {"emotions.fearful": 1.2, "expressive.expressive": 0.8}, 0, 0.9, 6, 1),
    "angry": (21, {"emotions.angry": 1.3, "mood.dominance": 1.0}, 1.0, 1.0, 6, 1),
    "awe": (17, {"expressive.expressive": 1.6, "mood.articulation": 1.0}, 0.5, 1.4, 7, 2),
    "joy": (23, {"emotions.happy": 1.2, "expressive.expressive": 1.0}, 0.5, 0.9, 6.5, 2),
    "plead": (18, {"emotions.sad": 1.0, "expressive.expressive": 1.4}, -0.5, 1.2, 6, 1),
    "whisper": (18, {"delivery.whisper": 1.6}, -3, 1.4, 0, 0),
}
FROM_MOOD = {"calm": "narrate", "tender": "warm", "sad": "sad", "tense": "tense", "joy": "joy", "awe": "awe"}
EXPRESSIVE = "expressive.expressive"
# Seconds of pause at each sign.
REST = {",": 0.17, ";": 0.25, ":": 0.25, "—": 0.25, "…": 0.44, "।": 0.33, ".": 0.33, "!": 0.35, "?": 0.38}
# Hard words the voice reads better in another spelling, found by listening to both with the recognizer. "sayings" in a story go first.
NAMES = {"hi": {"धृतराष्ट्र": "ध्रितराष्ट्र", "एकलव्य": "एकलव्व्य", "द्रोणाचार्य": "द्रोणा चार्य", "ब्रह्मास्त्र": "ब्रम्हास्त्र", "ज्ञान": "ग्यान", "ऋषि": "रिशि"}}
TAKES = 4
GOOD = 0.04  # share of letters the recognizer may hear differently


def home() -> Path:
    return Path(os.environ.get("POTATOCUT_MODELS") or "models") / "storyteller"


def program() -> Path | None:
    name = "zonos3-server.exe" if sys.platform == "win32" else "zonos3-server"
    for p in (os.environ.get("POTATOCUT_STORYTELLER"), home() / name):
        if p and Path(p).is_file():
            return Path(p).resolve()
    return None


def system() -> str:
    return "windows-x64" if sys.platform == "win32" else "linux-x64" if sys.platform == "linux" and platform.machine() == "x86_64" else ""


def available() -> bool:
    """Installed, or ready to be downloaded for this kind of computer."""
    return program() is not None or system() in PROGRAMS


def ready() -> bool:
    if program() is None and system() in PROGRAMS:
        zipped = home() / "program.zip"
        download(PROGRAM + f"storyteller-{system()}.zip", zipped, PROGRAMS[system()], "the storyteller program")
        with zipfile.ZipFile(zipped) as z:
            z.extractall(home())
        zipped.unlink()
        if sys.platform != "win32":
            (home() / "zonos3-server").chmod(0o755)
    return program() is not None


def download(url: str, target: Path, want: str, what: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {what}. This happens once.", flush=True)
    part, digest = target.with_name(target.name + ".part"), hashlib.sha256()
    try:
        with urllib.request.urlopen(url, timeout=60) as r, part.open("wb") as f:
            while block := r.read(1 << 20):
                digest.update(block)
                f.write(block)
    except OSError as e:
        raise PotatoError(f"{what[0].upper()}{what[1:]} could not be downloaded: {e}") from e
    if digest.hexdigest() != want:
        part.unlink()
        raise PotatoError("The voice file arrived damaged. Try again.")
    part.replace(target)


def sentences(text: str) -> list[str]:
    """Whole sentences. A voice needs all of a sentence to give it a tune, so commas stay inside."""
    out = [p.strip() for p in re.findall(r"[^.!?।…]+[.!?।…\"'”’)]*\s*", text)]
    out = [p for p in out if re.search(r"\w", p)]
    i = 0
    while i < len(out) and len(out) > 1:  # one or two words alone are mumbled, so they join a neighbour
        if len(out[i].split()) < 3:
            k = max(0, i - 1)
            out[k:k + 2] = [out[k] + " " + out[k + 1]]
            i = k
        else:
            i += 1
    return out


def letters(text: str) -> str:
    """Only what can be heard: spelling differences such as ज़/ज, short and long vowels and nasal dots do not count."""
    text = unicodedata.normalize("NFD", text.lower())
    text = "".join(c for c in text if c.isalnum() or "\u093e" <= c <= "\u094c")
    return text.translate(str.maketrans({"ई": "इ", "ऊ": "उ", "\u0940": "\u093f", "\u0942": "\u0941", "ए": "य", "\u0901": None, "\u0902": None, "\u093c": None}))


def differ(a: str, b: str) -> float:
    """Share of letters that are wrong in b."""
    a, b = letters(a), letters(b)
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        old, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            old, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, old + (x != y))
    return row[-1] / max(1, len(a))


def fetch(voice: str) -> Path:
    """The model and one voice, downloaded once. About 1.1 GB."""
    folder = home()
    need = ["backbone-ptq-edit.gguf", "zac-keep2.gguf", "steer.gguf"]
    if voice not in OWN_VOICES:
        need += [f"voices/{voice}{end}" for end in (".wav", ".codes.npy", ".embedding.npy")]
    for name in need:
        if not (folder / name).is_file():
            download(MODEL.format(rev=REVISION) + name, folder / name, FILES[name], f"the storyteller voice ({name})")
    return folder


def clear(note: Path) -> None:
    """Stop a voice program that stayed behind because its PotatoCut window was closed. It would keep 1.6 GB of memory."""
    try:
        owner, left = (int(n) for n in note.read_text().split())
    except (OSError, ValueError):
        return

    def named(pid: int) -> str:
        if os.name == "nt":
            return subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout.lower()
        try:
            return Path(f"/proc/{pid}/cmdline").read_text().lower()
        except OSError:
            return ""

    # Numbers are used again by other programs, so look at the name, and leave it alone while its PotatoCut still runs.
    if "zonos3-server" in named(left) and not any(n in named(owner) for n in ("potatocut", "python")):
        try:
            os.kill(left, signal.SIGTERM)
        except OSError:
            pass


class Server:
    """The voice program, started when the first line is read and stopped when PotatoCut ends."""
    running = None

    def __init__(self):
        exe, folder = program(), home().resolve()
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        (folder / "voices").mkdir(exist_ok=True)
        clear(folder / "server.pid")
        self.log = (folder / "log.txt").open("wb")
        self.process = subprocess.Popen([str(exe), str(folder / "backbone-ptq-edit.gguf"), "--zac", str(folder / "zac-keep2.gguf"), "--steer", str(folder / "steer.gguf"),
                                         "--tts-default-voices-dir", str(folder / "voices"), "--port", str(self.port), "--batch", "1"], stdout=self.log, stderr=self.log)
        (folder / "server.pid").write_text(f"{os.getpid()} {self.process.pid}")
        atexit.register(self.stop)
        self.voices = {}
        for _ in range(240):
            if self.process.poll() is not None:
                break
            try:
                self.voices = {v["original_name"].rsplit(".", 1)[0]: v["id"] for v in json.loads(self.ask("/v2/speakers"))["speakers"]}
                return
            except (OSError, ValueError):
                time.sleep(0.5)
        self.stop()
        raise PotatoError(f"The storyteller voice did not start. See {folder / 'log.txt'}, or use another voice.")

    def ask(self, path: str, body: dict | None = None) -> bytes:
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", json.dumps(body).encode() if body else None, {"Content-Type": "application/json"})
        # Never through a proxy: this is a program on this computer.
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(r, timeout=600) as answer:
            return answer.read()

    def stop(self):
        if self.process.poll() is None:
            self.process.terminate()
            self.process.wait(10)
        self.log.close()
        Server.running = None

    @classmethod
    def get(cls):
        cls.running = cls.running or cls()
        return cls.running


def pitch(sound: np.ndarray, rate: int) -> float:
    """The middle pitch of a voice in Hz, or 0. Enough to notice a take that climbs into a shout."""
    size, found = rate // 20, []
    step = max(1, rate // 11025)
    low = sound[: len(sound) // step * step].reshape(-1, step).mean(1)
    r, size = rate / step, size // step * 2
    for i in range(0, len(low) - size, size):
        x = low[i:i + size] - low[i:i + size].mean()
        if np.abs(x).max() < 0.05:
            continue
        c = np.correlate(x, x, "full")[size - 1:]
        a, b = int(r / 450), int(r / 65)
        k = a + int(np.argmax(c[a:b]))
        if c[k] > 0.45 * c[0]:
            found.append(r / k)
    return float(np.median(found)) if len(found) > 2 else 0.0


def tune(sound: np.ndarray, rate: int) -> tuple[np.ndarray, int]:
    """The pitch of a voice every 10 ms in Hz, 0 where there is none, and the number of samples in a step."""
    down = max(1, rate // 11025)
    low = sound[: len(sound) // down * down].reshape(-1, down).mean(1)
    r, hop = rate / down, rate // 100
    half, a, b = int(r * 0.025), int(r / 420), int(r / 65)
    low, out = np.pad(low, (half, half + b)), []
    for i in range(0, len(sound), hop):
        x = low[i // down:i // down + 2 * half]
        if len(x) < 2 * half or np.sqrt(np.mean(x * x)) < 0.008:
            out.append((0.0, 0.0))
            continue
        x = x - x.mean()
        n = 4 * half
        c = np.fft.irfft(np.abs(np.fft.rfft(x, n)) ** 2)[:b + 1]
        c = c / (c[0] + 1e-9) / (1 - np.arange(b + 1) / (2 * half))
        near = [k for k in range(a + 1, b) if c[k] > c[k - 1] and c[k] >= c[k + 1]]
        best = max((c[k] for k in near), default=0)
        k = next((k for k in near if c[k] > 0.88 * best), 0)  # the first strong peak, so not half the pitch
        out.append((r / k, best) if k and best > 0.5 else (0.0, 0.0))
    f = np.array([p for p, _ in out])
    voiced = f[f > 0]
    if len(voiced) < 5:
        return np.zeros(len(f)), hop
    mid = np.median(voiced)
    f[(f > mid * 2.3) | (f < mid / 2.3)] = 0
    for i in range(2, len(f) - 2):  # single wrong steps
        around = f[i - 2:i + 3]
        around = around[around > 0]
        if f[i] and (len(around) < 3 or abs(np.log2(f[i] / np.median(around))) > 0.25):
            f[i] = np.median(around) if len(around) >= 3 else 0
    return f, hop


def livelier(sound: np.ndarray, rate: int, more: float = 1.0, higher: float = 0.0) -> np.ndarray:
    """The same words with a bigger tune: every rise and fall is `more` times as large, and all is `higher` semitones up.

    The sound is cut into single swings of the voice, which are laid down again closer or further apart. Its colour and speed stay."""
    f, hop = tune(sound, rate)
    voiced = f > 0
    if not voiced.any() or (abs(more - 1) < 0.02 and abs(higher) < 0.05):
        return sound
    mid = float(np.exp(np.mean(np.log(f[voiced]))))
    spots = np.arange(len(f))
    whole = np.interp(spots, spots[voiced], np.log2(f[voiced] / mid))  # the tune, carried on between the voiced parts
    whole = np.convolve(np.pad(whole, 2, "edge"), np.ones(5) / 5, "valid")
    last = spots[voiced][-1]  # the end of a line keeps its own tune: a stretched ending sounds like a machine
    calm = np.clip((last - spots) / 30, 0, 1)
    shift = np.clip(whole * 12 * (more - 1) * calm + higher, -5, 6)
    ratio = 2 ** (shift / 12)
    at = lambda n: min(len(f) - 1, n // hop)
    marks, pos = [], 0  # one mark at the top of every swing
    while pos < len(sound):
        k = at(pos)
        period = int(rate / f[k]) if f[k] else rate // 120
        if f[k] and marks:
            a, b = max(0, marks[-1] + int(period * 0.75)), min(len(sound), marks[-1] + int(period * 1.25) + 1)
            if at(marks[-1]) and f[at(marks[-1])] and b - a > 2:
                pos = a + int(np.argmax(sound[a:b]))
        elif f[k]:
            b = min(len(sound), pos + period)
            pos += int(np.argmax(sound[pos:b]))
        if marks and pos <= marks[-1]:
            pos = marks[-1] + max(1, period // 2)
        if pos >= len(sound):
            break
        marks.append(pos)
        pos += period
    marks = np.array(marks)
    if len(marks) < 4:
        return sound
    out, weight, to = np.zeros(len(sound) + rate // 10), np.zeros(len(sound) + rate // 10), float(marks[0])
    while to < len(sound):
        i = int(np.clip(np.searchsorted(marks, to), 1, len(marks) - 1))
        i = i if abs(marks[i] - to) < abs(marks[i - 1] - to) else i - 1
        m = marks[i]
        k = at(m)
        period = int(np.clip(marks[min(i + 1, len(marks) - 1)] - marks[max(i - 1, 0)], 2, rate // 25) / (2 if 0 < i < len(marks) - 1 else 1))
        a, b = max(0, m - period), min(len(sound), m + period)
        window = 0.5 - 0.5 * np.cos(np.pi * np.minimum(np.arange(a, b) - (m - period), (m + period) - np.arange(a, b)) / period)
        start = int(round(to)) - (m - a)
        if start >= 0 and start + b - a <= len(out):
            out[start:start + b - a] += sound[a:b] * window
            weight[start:start + b - a] += window
        to += period / (ratio[k] if f[k] else 1.0)
    out = out[:len(sound)] / np.maximum(weight[:len(sound)], 0.35)
    return out.astype(np.float32)


def reach(sound: np.ndarray, rate: int, swing: float) -> float:
    """How many times larger the tune has to be for a swing of so many semitones. Never smaller, and not so large that it sounds sung."""
    f, _ = tune(sound, rate)
    f = f[f > 0]
    now = float(np.std(12 * np.log2(f / np.median(f)))) if len(f) > 10 else 0
    return min(1.7, max(1.0, swing / now)) if now > 0.5 else 1.0


def treat(sound: np.ndarray, deeper: float = 0, gain: float = 0) -> np.ndarray:
    """Warmth, evenness and, for a character, a smaller or bigger voice. 44.1 kHz in, 48 kHz out."""
    from .voice import RATE

    k = 2 ** (-deeper / 12)
    steps = [f"asetrate={round(OWN * k)}", f"aresample={OWN}", f"atempo={1 / k:.5f}"] if deeper else []
    steps += ["highpass=f=65", "equalizer=f=150:t=q:w=0.9:g=2.5", "equalizer=f=420:t=q:w=1:g=-1.5", "equalizer=f=3400:t=q:w=1:g=1.5",
              "acompressor=threshold=-22dB:ratio=2:attack=15:release=200:makeup=1.5", f"volume={gain}dB", f"aresample={RATE}"]
    p = subprocess.run([tool("ffmpeg"), "-v", "error", "-f", "f32le", "-ar", str(OWN), "-ac", "1", "-i", "-", "-af", ",".join(steps), "-f", "f32le", "-ac", "1", "-"],
                       input=sound.astype("<f4").tobytes(), capture_output=True)
    if p.returncode:
        raise PotatoError(f"The voice could not be finished:\n{p.stderr.decode(errors='replace')[-400:]}")
    return np.frombuffer(p.stdout, dtype="<f4").copy()


def sign(word: str) -> str:
    """The punctuation at the end of a word, or nothing."""
    word = re.sub(r"[\"'”’)]+$", "", word)
    return "…" if word.endswith(("...", "…")) else word[-1:] if word[-1:] in tuple(",;:—।.!?") else ""


def rests(sound: np.ndarray, words: list[str], times: list[float]) -> list[tuple[int, int, str, int]]:
    """The quiet places between words as (start, end, punctuation before it, number of the word before it). Start and end in samples."""
    size = OWN // 100
    n = len(sound) // size
    loud = np.sqrt(np.mean(sound[:n * size].reshape(n, size) ** 2, axis=1) + 1e-12)
    quiet = loud < np.percentile(loud, 95) * 10 ** (-36 / 20)
    out, i = [], 0
    starts = np.array(times)
    while i < n:
        j = i
        while j < n and quiet[j]:
            j += 1
        if j - i >= 8 and i > 0 and j < n:
            # The recognizer puts the start of the next word somewhere in the pause, or close to it.
            far = np.maximum(np.maximum(i / 100 - starts, starts - j / 100), 0)
            k = int(np.argmin(far))
            mark = ""
            if k and far[k] < 0.3:
                mark = sign(words[k - 1])
                # Sometimes it hears the next word begin before the pause. A pause with no sign, one short word after a sign that got no pause, belongs to that sign.
                if not mark and k > 1 and sign(words[k - 2]) and i / 100 - starts[k - 1] < 0.35 and not (out and out[-1][3] == k - 2):
                    k -= 1
                    mark = sign(words[k - 1])
            out.append((i * size, j * size, mark, k - 1))
        i = max(j, i + 1)
    return out


def breathe(sound: np.ndarray, words: list[str], times: list[float], slow: dict, asked: dict) -> tuple[np.ndarray, list[float], list[int]]:
    """Pauses with the length a storyteller gives them: short at a comma, longer at a full stop, none inside a phrase.

    Only the quiet middle of a pause is shortened or made longer, so each word keeps its own ending. slow: a factor for the pause after
    the last word of each sentence. asked: pauses in seconds that the story wants after a word. Also returns where each sentence ends."""
    out, at, cuts, moved = [], 0, {}, []
    times, luck = list(times), np.random.default_rng(len(sound))
    for a, b, mark, k in rests(sound, words, times):
        if mark and k + 1 < len(times):
            times[k + 1] = b / OWN - 0.02  # the next word begins when the voice returns
        last = mark and k in slow
        want = REST.get(mark, 0.07) * luck.uniform(0.85, 1.15)
        if last:
            want = asked.get(k, want * min(1.3, slow[k] ** 0.7))
        now, keep = (b - a) / OWN, 0.055  # what stays untouched next to the words
        if not mark and now < 0.16:
            continue
        want = max(want, 2 * keep)
        middle = a + round((b - a) * 0.6)
        change = round((want - now) * OWN)
        if change < 0:
            # Most of what stays is before the cut, where the voice fades away; a little is left before the next word.
            x = a + round(max(keep, (want - keep) * 0.75) * OWN)
            y = x - change
            fade = min(OWN // 200, x - at)
            piece = sound[at:x].copy()
            piece[len(piece) - fade:] *= np.linspace(1, 0, fade)
            out += [piece]
            at = y
        elif change > 0 and mark:
            out += [sound[at:middle], np.zeros(change, dtype=np.float32)]
            at = middle
        else:
            continue
        moved.append((middle / OWN, change / OWN))
        if last:
            cuts[k] = sum(map(len, out))
    out.append(sound[at:])
    done = np.concatenate(out).astype(np.float32)
    new = [t + sum(d for m, d in moved if m < t + 0.03) for t in times]
    total, ends = 0, []
    for k in sorted(slow)[:-1]:  # a sentence without a pause after it is cut where its last word ends
        total = cuts.get(k, round((new[k + 1] - 0.02) * OWN) if k + 1 < len(new) else len(done))
        ends.append(int(np.clip(total, ends[-1] if ends else 0, len(done))))
    soft = round(0.32 * OWN)  # the voice sinks a little at the end of a sentence
    for e in [*ends, len(done)]:
        voice_ends = e - 1
        block = np.abs(done[max(0, e - OWN):e])
        loud = np.flatnonzero(block > 0.02)
        if len(loud):
            voice_ends = max(0, e - OWN) + int(loud[-1])
        a = max(0, voice_ends - soft)
        done[a:voice_ends] *= 10 ** (np.linspace(0, -6, voice_ends - a) / 20)
        done[voice_ends:e] *= 10 ** (-6 / 20)
    return done, new, ends


def room(sound: np.ndarray, rate: int) -> np.ndarray:
    """A small quiet room around the voice: a soft tail after each word and the faint sound of air. Without it every pause is dead silent, as only a machine is."""
    luck = np.random.default_rng(7)
    n = round(0.32 * rate)
    tail = luck.standard_normal(n) * np.exp(-6.9 * np.arange(n) / n)
    band = lambda x, low, high: np.fft.irfft(np.fft.rfft(x) * ((f := np.fft.rfftfreq(len(x), 1 / rate)) > low) / (1 + (f / high) ** 2), len(x))
    tail = band(tail, 220, 3500)
    tail = np.concatenate([np.zeros(round(0.012 * rate)), tail / np.sqrt(np.sum(tail ** 2))])
    size = 1 << 17
    wet, spectrum = np.zeros(len(sound) + size + len(tail)), np.fft.rfft(tail, 2 * size)
    for i in range(0, len(sound), size):
        part = np.fft.irfft(np.fft.rfft(sound[i:i + size], 2 * size) * spectrum)[: size + len(tail)]
        wet[i:i + len(part)] += part
    air = band(luck.standard_normal(rate * 4), 40, 700)
    air *= 10 ** (-62 / 20) / air.std()
    return (sound + 0.15 * wet[: len(sound)] + np.resize(air, len(sound))).astype(np.float32)


def level(sound: np.ndarray) -> np.ndarray:
    """The same loudness for every line, before the tone makes it louder or softer."""
    loud = sound[np.abs(sound) > 0.02]
    return sound * (0.11 / max(1e-4, float(np.sqrt(np.mean(loud ** 2))))) if len(loud) else sound


class Storyteller:
    def __init__(self, name: str, speed: float, sayings: dict, deeper: float = 0):
        self.file, self.lang = VOICES[name]
        # The person's own sayings win. In English the voice reads these names well as they are.
        self.speed, self.deeper, self.sayings = speed, deeper, {**NAMES.get(self.lang, {}), **sayings}
        self.ear = None

    def _spoken(self, text: str) -> str:
        from .voice import replace

        return replace(text, self.sayings)

    def key(self, text: str, tone: str) -> str:
        return hashlib.sha1(repr((self.file, self.speed, self._spoken(text), tone, TONES[tone], self.deeper, 7)).encode()).hexdigest()[:16]

    def speaker(self, server: Server) -> dict:
        if self.file in OWN_VOICES:
            return {"speaker_reference_codes": np.load(VOICE_FOLDER / f"{self.file}.npy").tolist()}
        return {"speaker_embedding_id": server.voices[self.file.split("/")[1]]}

    def hear(self, sound: np.ndarray) -> list[dict]:
        """What the speech recognizer hears, as words with times."""
        from .transcribe import listen

        n = round(len(sound) * 16000 / OWN)
        low = np.interp(np.arange(n) * OWN / 16000, np.arange(len(sound)), np.convolve(sound, np.ones(3) / 3, "same")).astype(np.float32)
        return listen(low, self.lang[:2], "small" if self.lang.startswith("en") else "large-v3-turbo")

    def take(self, text: str, spans: list[tuple], rate: float, seed: int) -> np.ndarray:
        # From the third try on, less acting: clear words matter more.
        less = 0.5 if seed > 2 else 1
        spans = [{"start": a, "end": b, "controls": {k: round(v * less, 2) for k, v in c.items()}} for a, b, c in spans if c]
        server = Server.get()
        try:
            raw = server.ask("/v2/generate", {"text": text, "language": self.lang, "stream": False, "seed": seed, "speaker_mode": "reference", **self.speaker(server), "controls": {EXPRESSIVE: less},
                                              "control_spans": spans or None, "condition_values": {"speaking_rate": round(rate * self.speed / 0.9 * (1 if self.lang == "hi" else 0.72), 1)}})
        except OSError as e:
            raise PotatoError(f"The storyteller voice stopped while reading {text!r}: {e}. See {home() / 'log.txt'}.") from e
        return np.frombuffer(raw, dtype="<f4").copy()

    def read(self, text: str, tone: str = "narrate") -> tuple[np.ndarray, list[float]]:
        return self.tell([(text, tone, None)])[:2]

    def tell(self, lines: list[tuple]) -> tuple[np.ndarray, list[float], list[float]]:
        """Read lines that follow each other in one flow, like a person does. lines: (text, tone, seconds of pause after it or None).

        Returns the sound at 48 kHz, the start time of every word as written, and the time where every line ends."""
        from .voice import RATE

        if not ready():
            raise PotatoError("The storyteller voice is not installed. Run scripts/setup.ps1 again, or choose another voice, such as hindi-man.")
        fetch(self.file)
        parts = [[p, tone, None] for text, tone, _ in lines for p in sentences(text)]
        k, lasts = -1, []
        for text, _, pause in lines:
            k += len(sentences(text))
            parts[k][2] = pause
            lasts.append(k)
        text, spans = "", []
        for i, (p, tone, _) in enumerate(parts):
            said = self._spoken(p)
            a = len(text)
            text += said
            spans.append((a, len(text), {n: v for n, v in TONES[tone][1].items() if n != EXPRESSIVE}))
            if i + 1 < len(parts):  # a mark that asks for a pause
                text += ("\ue004" if p.rstrip("\"'”’) ").endswith("…") or p.rstrip().endswith("...") else "\ue003") + " "
        rate = sum(TONES[t][0] * len(p) for p, t, _ in parts) / max(1, sum(len(p) for p, *_ in parts))
        words = [w for p, *_ in parts for w in p.split()]
        written, best = " ".join(p for p, *_ in parts), None
        for seed in range(1, TAKES + 1):
            sound = self.take(text, spans, rate, seed)
            heard = self.hear(sound)
            times = self.place(written, words, heard, len(sound) / OWN)
            wrong = differ(written, " ".join(w["text"] for w in heard))
            odd = sum(0.03 for a, b, mark, _ in rests(sound, words, times) if not mark and b - a > 0.22 * OWN) if times else 0.1
            rough = wrong + odd + (0.3 if len(sound) / OWN > 1.5 + len(written) * 0.16 else 0) + (0.2 if pitch(sound, OWN) > 1.4 * self.normal() else 0)
            if best is None or rough < best[0]:
                best = (rough, sound, times)
            if rough <= GOOD:
                break
        rough, sound, times = best
        if rough > 0.2:
            print(f'  Listen to this, it may be unclear: "{written}". A respelling in "sayings" can help.', flush=True)
        sound = level(sound)
        if times is None:
            from .voice import spread

            times, cuts, k = spread(words, 0.05, len(sound) / OWN), [], 0
            for p, *_ in parts[:-1]:
                k += len(p.split())
                cuts.append(round((times[k] - 0.02) * OWN))
        else:
            ends, pauses, k = {}, {}, -1
            for p, tone, pause in parts:
                k += len(p.split())
                ends[k] = tone
                if pause is not None:
                    pauses[k] = pause
            sound, times, cuts = breathe(sound, words, times, {k: TONES[t][3] for k, t in ends.items()}, pauses)
            pieces, at = [], 0
            for (p, tone, _), end in zip(parts, [*cuts, len(sound)]):  # each sentence gets the tune of its tone
                piece = sound[at:end]
                *_, swing, higher = TONES[tone]
                if len(piece) > OWN // 5:
                    piece = livelier(piece, OWN, reach(piece, OWN, swing), higher * 0.6) * 10 ** (TONES[tone][2] / 20)
                pieces.append(piece)
                at = end
            sound = np.concatenate(pieces)
        for i in range(1, len(times)):  # words never go backwards
            times[i] = max(times[i], times[i - 1] + 0.02)
        done = treat(sound, self.deeper)
        cuts = [*(c / OWN for c in cuts), len(done) / RATE]
        return done, [round(min(t, len(done) / RATE - 0.03), 3) for t in times], [round(cuts[k], 3) for k in lasts]

    def place(self, written: str, words: list[str], heard: list[dict], length: float) -> list[float] | None:
        from .voice import match

        try:
            where = match([written], heard, length)[0][2] if heard else None
        except PotatoError:
            return None
        return where if where and len(where) == len(words) else None

    def normal(self) -> float:
        return OWN_VOICES[self.file][1] if self.file in OWN_VOICES else 215 if "_F_" in self.file else 128
