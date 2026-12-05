"""Deteksi wake word secara lokal di CPU: "Hey <nama>" (Vosk) atau "Hey Jarvis" (openWakeWord, cadangan)."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np


def _default_model() -> object:
    import openwakeword
    from openwakeword.model import Model

    try:
        return Model(
            wakeword_models=["hey_jarvis"], inference_framework="onnx", vad_threshold=0.5
        )
    except Exception:  # model belum diunduh: unduh sekali lalu coba lagi
        openwakeword.utils.download_models()
        return Model(
            wakeword_models=["hey_jarvis"], inference_framework="onnx", vad_threshold=0.5
        )


class WakeDetector:
    def __init__(
        self,
        threshold: float,
        model: object | None = None,
        cooldown_s: float = 2.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._threshold = threshold
        self._model = model if model is not None else _default_model()
        self._cooldown_s = cooldown_s
        self._clock = clock
        self._last_trigger: float | None = None

    def process(self, chunk: bytes) -> bool:
        scores = self._model.predict(np.frombuffer(chunk, dtype=np.int16))
        score = max(scores.values()) if scores else 0.0
        if score < self._threshold:
            return False
        now = self._clock()
        if self._last_trigger is not None and now - self._last_trigger < self._cooldown_s:
            return False
        self._last_trigger = now
        return True

    def reset(self) -> None:
        reset = getattr(self._model, "reset", None)
        if callable(reset):
            reset()


VOSK_MODEL_DIR = Path("models") / "vosk-model-small-en-us-0.15"


GREETINGS = ("hey", "hi", "hello", "halo", "okay")  # "Hai/Halo/Oke Emma" juga boleh


def wake_grammar(name: str) -> list[str]:
    """Kosakata terbatas untuk Vosk: sapaan + nama panggilan; kata lain jadi [unk]."""
    n = name.strip().lower()
    return [f"{greet} {n}" for greet in GREETINGS] + [n, "[unk]"]


# Keyakinan minimal Vosk untuk kata nama. Uji suara sintetis lewat "speaker" (80 kalimat YouTube/obrolan):
# nama saja di hasil parsial = 56 pemicu palsu; "hey" + nama di hasil final dengan keyakinan ini = 0,
# sementara 23 dari 24 ucapan "Hey Emma" tetap tertangkap.
MIN_NAME_CONF = 0.85
# "Emma" saja hanya diterima sebagai ucapan tersendiri (tanpa kata lain sebelum/sesudahnya) dan sangat yakin:
# di suara video, nama hampir selalu diapit kata lain ([unk]), jadi tetap ditolak.
MIN_NAME_ALONE_CONF = 0.95


def heard_wake_phrase(words: list[dict], name: str) -> bool:
    """True bila nama didahului sapaan (hey/hi/hello/halo/okay) dengan yakin, atau diucapkan sendirian dengan sangat yakin."""
    name = name.strip().lower()
    if len(words) == 1 and words[0].get("word") == name:
        return words[0].get("conf", 0.0) >= MIN_NAME_ALONE_CONF
    for prev, word in zip(words, words[1:]):
        if prev.get("word") in GREETINGS and word.get("word") == name and word.get("conf", 0.0) >= MIN_NAME_CONF:
            return True
    return False


def _default_recognizer(name: str, model_dir: Path) -> object:
    from vosk import KaldiRecognizer

    from jarvis.vosk_model import get_model

    rec = KaldiRecognizer(get_model(str(model_dir)), 16000, json.dumps(wake_grammar(name)))
    rec.SetWords(True)  # perlu keyakinan per kata
    return rec


# Kalimat bangun yang dikenali langsung di PC (tanpa Gemini). Model Vosk berbahasa Inggris, jadi "bangun"
# didekati dengan "bang gun"/"bang goon" dan "aktif" dengan "active".
WAKE_PHRASES = [
    "wake up", "wake", "bang gun", "bang goon", "come back", "mode normal", "normal mode", "normal",
    "mode active", "active", "active mode", "unmute", "i need you", "get up",
]


def wake_phrase_grammar(name: str) -> list[str]:
    n = name.strip().lower()
    return WAKE_PHRASES + [f"hey {n}", n, "[unk]"]


def is_wake_request(text: str, name: str = "emma") -> bool:
    """True bila salah satu kalimat bangun muncul utuh (kata per kata) di hasil pengenalan."""
    padded = f" {' '.join(text.lower().split())} "
    return any(f" {p} " in padded for p in WAKE_PHRASES)


class WakePhraseListener:
    """Mode tidur: kenali "wake up" / "bangun" / "mode normal" langsung di PC, tanpa Gemini.

    Hanya hasil akhir Vosk yang dipakai (tebakan sementara bisa keliru saat kalimat belum selesai).
    Hasil akhir keluar sekitar setengah detik setelah kamu berhenti bicara.
    """

    def __init__(self, name: str = "Emma", recognizer: object | None = None, model_dir: Path = VOSK_MODEL_DIR) -> None:
        self._name = name
        if recognizer is None:
            from vosk import KaldiRecognizer

            from jarvis.vosk_model import get_model

            recognizer = KaldiRecognizer(get_model(str(model_dir)), 16000, json.dumps(wake_phrase_grammar(name)))
        self._rec = recognizer

    def reset(self) -> None:
        self._rec.Reset()

    def feed(self, pcm: bytes) -> bool:
        if not pcm or not self._rec.AcceptWaveform(pcm):
            return False
        return is_wake_request(json.loads(self._rec.Result()).get("text", ""), self._name)


class NameWakeDetector:
    """Wake word "Hey <nama>" lewat pengenal suara Vosk (offline, tahan logat dan suara pelan)."""

    def __init__(
        self,
        name: str,
        recognizer: object | None = None,
        cooldown_s: float = 2.0,
        clock: Callable[[], float] = time.monotonic,
        model_dir: Path = VOSK_MODEL_DIR,
    ) -> None:
        self._name = name.strip().lower()
        self._rec = recognizer if recognizer is not None else _default_recognizer(name, model_dir)
        self._cooldown_s = cooldown_s
        self._clock = clock
        self._last_trigger: float | None = None

    def process(self, chunk: bytes) -> bool:
        # Hanya hasil final: hasil parsial terlalu mudah "mendengar" Emma di suara YouTube/teman.
        if not self._rec.AcceptWaveform(chunk):
            return False
        if not heard_wake_phrase(json.loads(self._rec.Result()).get("result", []), self._name):
            return False
        now = self._clock()
        if self._last_trigger is not None and now - self._last_trigger < self._cooldown_s:
            return False
        self._last_trigger = now
        self._rec.Reset()
        return True

    def reset(self) -> None:
        self._rec.Reset()
