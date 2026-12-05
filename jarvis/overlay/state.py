"""Status orb yang dibaca halaman overlay (thread-safe, tanpa ketergantungan GUI)."""

from __future__ import annotations

import math
import threading

import numpy as np

from jarvis.states import State

STATE_NAMES = {
    State.IDLE: "idle",
    State.LISTENING: "listening",
    State.THINKING: "thinking",
    State.SPEAKING: "speaking",
    State.ERROR: "error",
    State.SLEEPING: "sleeping",
}
FLOOR_RMS = 100.0  # di bawah ini dianggap hening
CEIL_RMS = 8000.0  # di atas ini dianggap penuh


def level_from_pcm(chunk: bytes) -> float:
    """Kekerasan suara 0..1 dalam skala log, cocok untuk animasi."""
    samples = np.frombuffer(chunk[: len(chunk) // 2 * 2], dtype=np.int16)
    if samples.size == 0:
        return 0.0
    rms = float(np.sqrt(np.mean(samples.astype(np.float64) ** 2)))
    if rms <= FLOOR_RMS:
        return 0.0
    return min(1.0, math.log(rms / FLOOR_RMS) / math.log(CEIL_RMS / FLOOR_RMS))


def covers_monitor(win: tuple[int, int, int, int], mon: tuple[int, int, int, int]) -> bool:
    """True bila jendela (kiri, atas, kanan, bawah) menutupi seluruh layar: tanda game/video layar penuh."""
    return win[0] <= mon[0] and win[1] <= mon[1] and win[2] >= mon[2] and win[3] >= mon[3]


class OverlayState:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state = "idle"
        self._level = 0.0
        self._caption = ""
        self._mode = "normal"

    def set_mode(self, mode: str) -> None:
        with self._lock:
            self._mode = mode

    def on_state(self, state: State) -> None:
        with self._lock:
            self._state = STATE_NAMES.get(state, "idle")
            if self._state != "listening":
                self._level = 0.0
            if self._state == "idle":
                self._caption = ""

    def on_mic_chunk(self, chunk: bytes) -> None:
        with self._lock:
            if self._state == "listening":
                self._level = level_from_pcm(chunk)

    def set_caption(self, text: str) -> None:
        with self._lock:
            self._caption = text

    def snapshot(self) -> dict:
        with self._lock:
            return {"state": self._state, "level": round(self._level, 3), "caption": self._caption, "mode": self._mode}


def should_hide(fullscreen_app: bool, state: str, mode: str = "normal") -> bool:
    """Sembunyikan orb saat ada aplikasi layar penuh (game, video, presentasi) atau selama mode game."""
    return fullscreen_app or mode == "game"


FPS_SMOOTH = 60  # berpikir (ungu) dan berbicara: animasi paling halus
FPS_ACTIVE = 30  # mendengarkan
FPS_IDLE = 12  # siaga dan orb sudah diam


def target_fps(state: str, level: float) -> int:
    """Laju bingkai orb: 60 fps saat berpikir/berbicara, 30 saat mendengar, 12 saat diam."""
    if state in ("thinking", "speaking"):
        return FPS_SMOOTH
    if state == "idle" and level < 0.01:
        return FPS_IDLE
    return FPS_ACTIVE
