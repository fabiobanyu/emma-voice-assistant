"""Status Jarvis yang ditampilkan ke pengguna (terminal sekarang, orb nanti)."""

from __future__ import annotations

from collections.abc import Callable
from enum import Enum


class State(Enum):
    IDLE = "siaga"
    LISTENING = "mendengar"
    THINKING = "berpikir"
    SPEAKING = "berbicara"
    ERROR = "gagal"
    SLEEPING = "tidur"


class StateBus:
    def __init__(self) -> None:
        self.current = State.IDLE
        self._subscribers: list[Callable[[State], None]] = []

    def subscribe(self, fn: Callable[[State], None]) -> None:
        self._subscribers.append(fn)

    def set(self, state: State) -> None:
        if state == self.current:
            return
        self.current = state
        for fn in self._subscribers:
            fn(state)
