import inspect
from types import SimpleNamespace as NS

import pytest

import potatocut.transcribe as tr
from potatocut.media import PotatoError

faster_whisper = pytest.importorskip("faster_whisper")


def fake(monkeypatch, fail_on=None, error="Library cublas64_12.dll is not found"):
    used = []

    class Model:
        def __init__(self, name, device, compute_type):
            used.append((name, device))
            self.device = device

        def transcribe(self, audio, **kw):
            real = inspect.signature(faster_whisper_transcribe).parameters
            assert set(kw) <= set(real)
            if fail_on and self.device != "cpu":
                raise RuntimeError(error)
            return iter([NS(words=[NS(start=1.0, end=1.4, word=" hello"), NS(start=1.4, end=2.0, word=" doston")])]), NS(language="hi")

    faster_whisper_transcribe = faster_whisper.WhisperModel.transcribe
    monkeypatch.setattr(faster_whisper, "WhisperModel", Model)
    return used


def test_words_come_back_with_measured_times(monkeypatch):
    used = fake(monkeypatch)
    name, lang, regions = tr._faster_whisper(None, [(0.9, 2.1)], "hinglish", "large-v3-turbo")
    assert used == [("large-v3-turbo", "auto")]
    assert regions[0]["exact"] and [w["text"] for w in regions[0]["words"]] == ["hello", "doston"]


def test_broken_graphics_card_falls_back_to_the_processor(monkeypatch):
    used = fake(monkeypatch, fail_on="gpu")
    tr._faster_whisper(None, [(0.9, 2.1)], "hi", "large-v3-turbo")
    assert [d for _, d in used] == ["auto", "cpu"]


def test_other_errors_are_explained(monkeypatch):
    fake(monkeypatch, fail_on="gpu", error="no internet")
    with pytest.raises(PotatoError, match="internet"):
        tr._faster_whisper(None, [(0.9, 2.1)], "hi", "large-v3-turbo")


def test_default_models_exist():
    from faster_whisper.utils import available_models
    from potatocut.cli import default_model
    assert {default_model(x) for x in ("en", "hi", "hinglish", "auto")} <= set(available_models())
