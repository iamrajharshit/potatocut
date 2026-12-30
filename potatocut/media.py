"""Small wrappers around FFmpeg."""
import json
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path


class PotatoError(Exception):
    """A problem the user can fix. Shown without a traceback."""


def tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise PotatoError(f"{name} was not found. Run scripts/setup.ps1, then open a new terminal.")
    return path


def run(args: list, **kw) -> subprocess.CompletedProcess:
    p = subprocess.run([str(a) for a in args], capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)
    if p.returncode:
        raise PotatoError(f"{Path(str(args[0])).stem} failed:\n{(p.stderr or p.stdout)[-1500:]}")
    return p


def probe(video: Path) -> dict:
    if not video.is_file():
        raise PotatoError(f"File not found: {video}")
    out = run([tool("ffprobe"), "-v", "error", "-show_streams", "-show_format", "-of", "json", video]).stdout
    data = json.loads(out)
    v = next((s for s in data["streams"] if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")), None)
    if not v:
        raise PotatoError(f"{video.name} has no video track.")
    w, h = v["width"], v["height"]
    rotation = next((int(d["rotation"]) for d in v.get("side_data_list", []) if "rotation" in d), 0)
    if abs(rotation) % 180 == 90:  # phone footage is often stored sideways
        w, h = h, w
    rate = v.get("avg_frame_rate", "30/1")
    fps = float(Fraction(rate)) if not rate.endswith("/0") else 30.0
    return {
        "duration": float(data["format"]["duration"]),
        "width": w,
        "height": h,
        "fps": round(fps, 3),
        "has_audio": any(s["codec_type"] == "audio" for s in data["streams"]),
    }


def extract_audio(video: Path, wav: Path) -> None:
    """16 kHz mono, which is what the speech models expect."""
    run([tool("ffmpeg"), "-v", "error", "-y", "-i", video, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", wav])


def read_wav(wav: Path):
    import wave

    import numpy as np

    with wave.open(str(wav)) as f:
        return np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16).astype("float32") / 32768
