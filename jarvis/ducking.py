"""Kecilkan sementara suara aplikasi lain (YouTube, Spotify, game) selama Emma mendengarkan.

Suara speaker yang bocor ke mic membuat Emma salah dengar dan ikut mengirim suara video ke Gemini.
Volume per aplikasi diturunkan saat Emma mendengarkan, lalu dikembalikan begitu Emma mulai berpikir.
Volume yang sudah diubah orang lain di tengah jalan tidak ditimpa.
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass

DUCK_FACTOR = 0.25  # volume aplikasi lain menjadi 25% dari semula
PLAYING_PEAK = 0.01  # puncak sinyal di atas ini = aplikasi sedang bersuara
TOLERANCE = 0.02


@dataclass(frozen=True)
class Session:
    key: tuple
    pid: int
    volume: float
    peak: float


class PycawSessions:
    """Sesi audio Windows (satu per aplikasi yang bersuara) lewat pycaw."""

    @staticmethod
    def _all():
        try:
            import comtypes

            comtypes.CoInitialize()
        except OSError:
            pass
        from pycaw.pycaw import AudioUtilities

        return AudioUtilities.GetAllSessions()

    @staticmethod
    def _key(s) -> tuple:
        return (s.ProcessId, s.InstanceIdentifier)

    def list(self) -> list[Session]:
        from pycaw.pycaw import IAudioMeterInformation

        out = []
        for s in self._all():
            try:
                peak = s._ctl.QueryInterface(IAudioMeterInformation).GetPeakValue()
                out.append(Session(self._key(s), s.ProcessId, s.SimpleAudioVolume.GetMasterVolume(), peak))
            except Exception:  # noqa: BLE001 - sesi bisa hilang saat dibaca
                continue
        return out

    def set_volume(self, key: tuple, volume: float) -> None:
        for s in self._all():
            if self._key(s) == key:
                s.SimpleAudioVolume.SetMasterVolume(max(0.0, min(1.0, volume)), None)


class Ducker:
    def __init__(self, sessions=None, factor: float = DUCK_FACTOR, own_pid: int | None = None) -> None:
        self._sessions = sessions if sessions is not None else PycawSessions()
        self._factor = factor
        self._own_pid = os.getpid() if own_pid is None else own_pid
        self._saved: dict[tuple, tuple[float, float]] = {}  # key -> (volume asli, volume dikecilkan)
        self._lock = threading.Lock()

    def _others(self) -> list[Session]:
        return [s for s in self._sessions.list() if s.pid not in (0, self._own_pid)]

    def duck(self) -> int:
        """Kecilkan aplikasi lain yang sedang bersuara. Kembalikan jumlah aplikasi yang dikecilkan."""
        with self._lock:
            if self._saved:
                return 0
            for s in self._others():
                if s.peak < PLAYING_PEAK or s.volume <= TOLERANCE:
                    continue
                low = s.volume * self._factor
                self._sessions.set_volume(s.key, low)
                self._saved[s.key] = (s.volume, low)
            return len(self._saved)

    def restore(self) -> None:
        with self._lock:
            saved, self._saved = self._saved, {}
            if not saved:
                return
            now = {s.key: s.volume for s in self._sessions.list()}
            for key, (original, low) in saved.items():
                if key in now and abs(now[key] - low) <= TOLERANCE:  # belum diubah orang lain
                    self._sessions.set_volume(key, original)

    def others_playing(self) -> bool:
        """True bila aplikasi lain (video, musik, game) sedang bersuara."""
        with self._lock:
            if self._saved:
                return True
        return any(s.peak >= PLAYING_PEAK for s in self._others())
