"""Speech to words with timings.

Result: {"language", "model", "regions": [{"start", "end", "words": [{"start", "end", "text"}], "exact"}]}
"exact" is false when word times are estimated from the length of each word.
"""
import os
import re
from pathlib import Path

from .media import PotatoError, read_wav

RATE = 16000
# Writes Hindi and Hinglish speech in Roman letters. Needs about 1.5 GB on disk.
HINGLISH_MODEL = "Hub84/faster-whisper-hinglish-prime"


def speech_regions(audio, min_silence=0.3) -> list[tuple[float, float]]:
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    opts = VadOptions(min_silence_duration_ms=int(min_silence * 1000), speech_pad_ms=60, min_speech_duration_ms=120)
    return [(s["start"] / RATE, s["end"] / RATE) for s in get_speech_timestamps(audio, opts)]


def spread(text: str, start: float, end: float) -> list[dict]:
    """Estimate word times by giving longer words more time."""
    words = text.split()
    total = sum(len(w) + 1 for w in words) or 1
    out, t = [], start
    for w in words:
        d = (end - start) * (len(w) + 1) / total
        out.append({"start": round(t, 3), "end": round(t + d, 3), "text": w})
        t += d
    return out


def assign(words: list[dict], regions: list[tuple[float, float]]) -> list[dict]:
    """Put each word in the speech region it overlaps most, or the nearest one."""
    out = [{"start": round(a, 3), "end": round(b, 3), "words": [], "exact": True} for a, b in regions]
    for w in words:
        # overlap in seconds; negative means the distance to the region
        max(out, key=lambda r: min(w["end"], r["end"]) - max(w["start"], r["start"]))["words"].append(w)
    return out


def _faster_whisper(audio, regions, language, model):
    from faster_whisper import WhisperModel

    name = HINGLISH_MODEL if model == "hinglish" else model
    lang = {"hinglish": "hi", "auto": None}.get(language, language)
    device = os.environ.get("POTATOCUT_DEVICE", "auto")

    def listen(dev):
        m = WhisperModel(name, device=dev, compute_type="int8")
        segments, info = m.transcribe(audio, language=lang, word_timestamps=True, vad_filter=True, condition_on_previous_text=False)
        return [
            {"start": round(w.start, 3), "end": round(w.end, 3), "text": w.word.strip()}
            for s in segments for w in (s.words or []) if w.word.strip()
        ], info

    try:
        try:
            words, info = listen(device)
        except Exception as e:
            if device == "cpu" or not re.search(r"cuda|cublas|cudnn|gpu|out of memory", str(e), re.I):
                raise
            print(f"The graphics card could not be used ({e}). Using the processor instead, which is slower.", flush=True)
            words, info = listen("cpu")
    except Exception as e:  # download and memory problems land here
        raise PotatoError(f"Transcription failed: {e}\nCheck your internet connection for the first download, or try --model small.") from e
    return name, info.language, assign(words, regions)


_ears: dict = {}


def listen(audio, language: str, model: str) -> list[dict]:
    """Words with times for a short piece of speech. The model stays loaded, because a story has many lines."""
    if model not in _ears:
        from faster_whisper import WhisperModel

        try:
            _ears[model] = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=max(1, (os.cpu_count() or 2) - 1))
        except Exception as e:
            raise PotatoError(f"The speech recognizer could not be loaded: {e}\nIt is downloaded once, so check your internet connection.") from e
    segments, _ = _ears[model].transcribe(audio, language=language, word_timestamps=True, beam_size=2, condition_on_previous_text=False)
    return [{"start": w.start, "end": w.end, "text": w.word.strip()} for s in segments for w in (s.words or []) if w.word.strip()]


def _sherpa(audio, regions, language, folder):
    """Optional backend: a folder with a Whisper model exported for sherpa-onnx. No word times, so they are estimated."""
    import sherpa_onnx

    d = Path(folder)
    pick = lambda part: str(next(iter(sorted(d.glob(f"*{part}.int8.onnx")) or sorted(d.glob(f"*{part}.onnx")))))
    lang = {"hinglish": "hi", "auto": ""}.get(language, language)
    rec = sherpa_onnx.OfflineRecognizer.from_whisper(
        pick("encoder"), pick("decoder"), str(next(d.glob("*tokens.txt"))), language=lang, num_threads=os.cpu_count() or 2)
    out, found = [], language
    for a, b in regions:
        text = ""
        for s in _pieces(a, b, 28):
            st = rec.create_stream()
            st.set_option("max_tokens_per_second", "25")  # Hindi needs far more tokens per word than English
            st.set_option("max_context_tokens", "440")
            st.accept_waveform(RATE, audio[int(s[0] * RATE):int(s[1] * RATE)])
            rec.decode_stream(st)
            text += " " + st.result.text.strip()
            found = st.result.lang or found
        out.append({"start": round(a, 3), "end": round(b, 3), "words": spread(text, a, b), "exact": False})
    return str(d), found, out


def _pieces(a, b, size):
    while b - a > size:
        yield a, a + size
        a += size
    yield a, b


def transcribe(wav: Path, language="auto", model="small") -> dict:
    audio = read_wav(wav)
    regions = speech_regions(audio)
    if not regions:
        return {"language": language, "model": None, "regions": []}
    if Path(model).is_dir() and list(Path(model).glob("*encoder*.onnx")):
        name, found, out = _sherpa(audio, regions, language, model)
    else:
        name, found, out = _faster_whisper(audio, regions, language, model)
    return {"language": language if language != "auto" else found, "model": name, "regions": out}
