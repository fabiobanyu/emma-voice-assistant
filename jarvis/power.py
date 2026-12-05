"""Timer daya PC: matikan / restart / tidurkan setelah sekian menit, dan batalkan."""

from __future__ import annotations

import subprocess
import threading
from collections.abc import Callable

MIN_DELAY_S = 30  # selalu ada jeda untuk membatalkan ("Emma, batalin")


def _run(args: list[str]) -> None:
    subprocess.run(args, capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _sleep_now() -> None:
    _run(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])


class PowerTimer:
    def __init__(self, run: Callable[[list[str]], None] = _run, sleep_now: Callable[[], None] = _sleep_now,
                 timer_factory=threading.Timer) -> None:
        self._run = run
        self._sleep_now = sleep_now
        self._timer_factory = timer_factory
        self._sleep_timer = None
        self.pending: str | None = None

    def schedule(self, action: str, minutes: float) -> int:
        """Jadwalkan 'matikan', 'restart', atau 'tidur'. Kembalikan jeda dalam detik."""
        seconds = max(MIN_DELAY_S, int(round(minutes * 60)))
        self.cancel()
        if action == "matikan":
            self._run(["shutdown", "/s", "/t", str(seconds)])
        elif action == "restart":
            self._run(["shutdown", "/r", "/t", str(seconds)])
        elif action == "tidur":
            self._sleep_timer = self._timer_factory(seconds, self._fire_sleep)
            self._sleep_timer.daemon = True
            self._sleep_timer.start()
        else:
            raise ValueError(action)
        self.pending = action
        return seconds

    def _fire_sleep(self) -> None:
        self.pending = None
        self._sleep_now()

    def cancel(self) -> bool:
        had = self.pending is not None
        self._run(["shutdown", "/a"])  # aman walau tidak ada jadwal
        if self._sleep_timer is not None:
            self._sleep_timer.cancel()
            self._sleep_timer = None
        self.pending = None
        return had
