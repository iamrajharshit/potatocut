"""Makes the sounds of the built-in pack from maths, so they are ours to give away. Run: python scripts/make_sounds.py"""
import wave
from pathlib import Path

import numpy as np

RATE = 48000
OUT = Path(__file__).parent.parent / "potatocut" / "packs" / "basic" / "sounds"
rng = np.random.default_rng(7)


def seconds(n):
    return np.arange(round(n * RATE)) / RATE


def band(x, low, high):
    f = np.fft.rfftfreq(len(x), 1 / RATE)
    return np.fft.irfft(np.fft.rfft(x) * np.exp(-((np.log2(np.maximum(f, 1)) - np.log2((low * high) ** 0.5)) / np.log2(high / low)) ** 2 * 3), len(x))


def save(name, x):
    x = x / np.abs(x).max() * 0.84
    n = round(0.004 * RATE)
    x[:n] *= np.linspace(0, 1, n)
    x[-n:] *= np.linspace(1, 0, n)
    with wave.open(str(OUT / f"{name}.wav"), "wb") as f:
        f.setnchannels(1), f.setsampwidth(2), f.setframerate(RATE)
        f.writeframes((x * 32767).astype("<i2").tobytes())


t = seconds(0.7)
noise = rng.normal(size=len(t))
rise = np.clip(t / 0.35, 0, 1)
save("whoosh", (band(noise, 200, 900) / 1.0 * (1 - rise * 0.7) + band(noise, 1200, 5000) * rise) * np.exp(-((t - 0.32) / 0.14) ** 2))
t = seconds(0.14)
save("pop", np.sin(2 * np.pi * (420 * t + 260 * 0.03 * (1 - np.exp(-t / 0.03)) * 4)) * np.exp(-t / 0.028))
t = seconds(0.05)
save("click", band(rng.normal(size=len(t)), 1500, 6000) * np.exp(-t / 0.005) + 0.4 * np.sin(2 * np.pi * 1800 * t) * np.exp(-t / 0.006))
t = seconds(1.2)
save("ding", sum(a * np.sin(2 * np.pi * 1046.5 * k * t) * np.exp(-t / d) for k, a, d in [(1, 1, 0.38), (2.01, 0.45, 0.22), (3.02, 0.2, 0.12), (5.4, 0.1, 0.05)]))
