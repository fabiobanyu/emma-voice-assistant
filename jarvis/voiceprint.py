"""Sidik suara: memastikan yang bicara adalah pemilik PC (x-vector dari model speaker Vosk)."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np

ASR_MODEL_DIR = Path("models") / "vosk-model-small-en-us-0.15"
SPK_MODEL_DIR = Path("models") / "vosk-model-spk-0.4"
VOICEPRINT_FILE = Path("models") / "sidik_suara.json"
MIN_SPK_FRAMES = 60  # ucapan terlalu pendek: x-vector belum bisa dipercaya

Embed = Callable[[bytes], "list[float] | None"]


def cosine_distance(a: Sequence[float], b: Sequence[float]) -> float:
    va, vb = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    return float(1.0 - va.dot(vb) / (np.linalg.norm(va) * np.linalg.norm(vb)))


def mean_vector(vectors: Sequence[Sequence[float]]) -> list[float]:
    return [float(x) for x in np.mean(np.asarray(vectors, dtype=np.float64), axis=0)]


def choose_threshold(owner: Sequence[float], others: Sequence[float]) -> float:
    """Ambang jarak: di tengah antara suara pemilik terjauh dan suara lain terdekat.

    Bila tumpang tindih, utamakan pemilik tetap dikenali (1,1 x jarak pemilik terjauh).
    """
    worst_owner, best_other = max(owner), min(others)
    if worst_owner < best_other:
        return (worst_owner + best_other) / 2
    return worst_owner * 1.1


class VoicePrint:
    def __init__(self, vector: Sequence[float], threshold: float, embed: Embed) -> None:
        self.vector = list(vector)
        self.threshold = threshold
        self._embed = embed
        self.last_distance: float | None = None

    def matches(self, pcm: bytes) -> bool:
        """True bila suara di pcm milik pemilik (atau terlalu pendek untuk dinilai)."""
        vec = self._embed(pcm)
        if vec is None:
            self.last_distance = None
            return True
        self.last_distance = cosine_distance(vec, self.vector)
        return self.last_distance <= self.threshold


def make_embedder(asr_dir: Path = ASR_MODEL_DIR, spk_dir: Path = SPK_MODEL_DIR) -> Embed:
    from vosk import KaldiRecognizer, SpkModel

    from jarvis.vosk_model import get_model

    model, spk = get_model(str(asr_dir)), SpkModel(str(spk_dir))

    def embed(pcm: bytes) -> list[float] | None:
        rec = KaldiRecognizer(model, 16000)
        rec.SetSpkModel(spk)
        for i in range(0, len(pcm), 8000):
            rec.AcceptWaveform(pcm[i : i + 8000])
        result = json.loads(rec.FinalResult())
        if "spk" not in result or result.get("spk_frames", 0) < MIN_SPK_FRAMES:
            return None
        return result["spk"]

    return embed


def load_voiceprint(path: Path = VOICEPRINT_FILE, embed: Embed | None = None) -> VoicePrint | None:
    """Muat sidik suara tersimpan; None bila belum direkam."""
    if not Path(path).exists():
        return None
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return VoicePrint(data["vector"], float(data["threshold"]), embed if embed is not None else make_embedder())
