"""Catatan cepat: satu file teks bertanggal di Documents\\Emma\\Catatan.txt."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from pathlib import Path


def default_path(home: Path | str | None = None) -> Path:
    return Path(home or Path.home()) / "Documents" / "Emma" / "Catatan.txt"


class Notes:
    def __init__(self, path: Path | str | None = None, now=datetime.now) -> None:
        self.path = Path(path) if path is not None else default_path()
        self._now = now

    def add(self, text: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(f"[{self._now():%Y-%m-%d %H:%M}] {text.strip()}\n")

    def entries(self) -> list[tuple[datetime, str]]:
        if not self.path.exists():
            return []
        out = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2})\] (.*)$", line)
            if m:
                out.append((datetime.strptime(m.group(1), "%Y-%m-%d %H:%M"), m.group(2)))
        return out

    def find(self, when: str = "hari_ini", keyword: str = "") -> list[tuple[datetime, str]]:
        today: date = self._now().date()
        days = {"hari_ini": [today], "kemarin": [today - timedelta(days=1)],
                "minggu_ini": [today - timedelta(days=i) for i in range(7)]}.get(when)
        k = keyword.strip().lower()
        return [(t, s) for t, s in self.entries()
                if (days is None or t.date() in days) and (not k or k in s.lower())]


def describe(found: list[tuple[datetime, str]], limit: int = 15) -> str:
    if not found:
        return "No matching notes."
    shown = found[-limit:]
    extra = f" (showing the last {limit} of {len(found)})" if len(found) > limit else ""
    return f"{len(found)} note(s){extra}: " + "; ".join(f"{t:%d %b %H:%M} {s}" for t, s in shown)
