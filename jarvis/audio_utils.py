"""Utilitas audio murni: ring buffer dan deteksi ucapan sederhana."""

from __future__ import annotations

import numpy as np


class RingBuffer:
    """Menyimpan byte audio terbaru, maksimal max_bytes."""

    def __init__(self, max_bytes: int) -> None:
        self._max = max_bytes
        self._buf = bytearray()

    def push(self, chunk: bytes) -> None:
        self._buf.extend(chunk)
        overflow = len(self._buf) - self._max
        if overflow > 0:
            del self._buf[:overflow]

    def drain(self) -> bytes:
        data = bytes(self._buf)
        self._buf.clear()
        return data


def is_speech(chunk: bytes, rms_threshold: float = 500.0) -> bool:
    """True bila RMS sampel int16 di chunk melewati ambang."""
    samples = np.frombuffer(chunk, dtype=np.int16)
    if samples.size == 0:
        return False
    rms = float(np.sqrt(np.mean(samples.astype(np.float64) ** 2)))
    return rms > rms_threshold


def _rms(chunk: bytes) -> float:
    samples = np.frombuffer(chunk, dtype=np.int16)
    if samples.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(samples.astype(np.float64) ** 2)))


class AdaptiveVAD:
    """Deteksi ucapan yang menyesuaikan diri dengan kebisingan ruangan.

    Suara dianggap ucapan bila lebih keras dari `ratio` x tingkat hening ruangan
    dan tidak lebih pelan dari `min_rms`. Tingkat hening turun cepat saat ruangan
    sunyi dan naik pelan saat ada derau tetap (kipas, AC).
    """

    HANG_CHUNKS = 6  # ~0,5 s setelah ucapan, ambang diturunkan (suku kata pelan di ujung kata)

    def __init__(self, min_rms: float = 120.0, ratio: float = 3.0) -> None:
        self.min_rms = min_rms
        self.ratio = ratio
        self.floor = min_rms / ratio
        self._hang = 0

    def is_speech(self, chunk: bytes) -> bool:
        rms = _rms(chunk)
        threshold = max(self.min_rms, self.floor * self.ratio)
        if self._hang > 0:  # histeresis: sedang bicara, jadi suara yang sedikit lebih pelan masih dihitung
            threshold = max(self.min_rms * 0.6, self.floor * 2.0)
        speaking = rms > threshold
        self._hang = self.HANG_CHUNKS if speaking else max(0, self._hang - 1)
        if rms < self.floor:
            self.floor += (rms - self.floor) * 0.3
        else:
            self.floor += (rms - self.floor) * (0.005 if speaking else 0.02)
        return speaking

    __call__ = is_speech


def normalize_pcm(pcm: bytes, target_peak: float = 20000.0, max_gain: float = 10.0) -> bytes:
    """Kuatkan audio int16 pelan agar puncaknya mendekati target_peak (tidak pernah dipelankan)."""
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float64)
    if samples.size == 0:
        return pcm
    peak = float(np.abs(samples).max())
    if peak == 0.0:
        return pcm
    gain = min(max(target_peak / peak, 1.0), max_gain)
    if gain == 1.0:
        return pcm
    return np.clip(np.round(samples * gain), -32768, 32767).astype(np.int16).tobytes()
