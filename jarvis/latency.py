"""Catatan latensi per sesi ke logs/latency.csv."""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

HEADER = "session_id,event,t_ms\n"


class LatencyLog:
    def __init__(self, log_dir: Path, clock: Callable[[], float] = time.monotonic) -> None:
        self._path = Path(log_dir) / "latency.csv"
        self._clock = clock
        self._rows: list[str] = []
        self._session_id = ""
        self._t0 = 0.0

    def mark(self, event: str) -> None:
        now = self._clock()
        if event == "wake":
            self._session_id = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            self._t0 = now
        t_ms = round((now - self._t0) * 1000)
        self._rows.append(f"{self._session_id},{event},{t_ms}\n")

    def flush(self) -> None:
        if not self._rows:
            return
        self._path.parent.mkdir(parents=True, exist_ok=True)
        new_file = not self._path.exists()
        with self._path.open("a", encoding="utf-8") as f:
            if new_file:
                f.write(HEADER)
            f.writelines(self._rows)
        self._rows.clear()
