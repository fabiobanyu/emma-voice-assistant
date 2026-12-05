"""Daftar (list) milik Fabio: belanja, to-do, tugas, dll. Disimpan sebagai .txt di Documents\\Emma\\Daftar."""

from __future__ import annotations

import difflib
import re
from datetime import datetime
from pathlib import Path

OPEN, DONE = "[ ]", "[x]"


def default_dir(home: Path | str | None = None) -> Path:
    return Path(home or Path.home()) / "Documents" / "Emma" / "Daftar"


def _clean_name(name: str) -> str:
    name = re.sub(r"^(daftar|list|catatan)\s+", "", name.strip(), flags=re.IGNORECASE)
    name = re.sub(r'[\\/:*?"<>|]+', " ", name).strip(" .")
    return (name or "Daftar")[:60].title()


class ListStore:
    def __init__(self, folder: Path | str | None = None) -> None:
        self.folder = Path(folder) if folder is not None else default_dir()

    # ----------------------------------------------------------- berkas
    def names(self) -> list[str]:
        if not self.folder.is_dir():
            return []
        return sorted(p.stem for p in self.folder.glob("*.txt"))

    def find(self, name: str) -> str | None:
        """Nama daftar yang ada paling cocok dengan ucapan (tidak peka huruf besar, toleran salah dengar)."""
        wanted = _clean_name(name).lower()
        names = self.names()
        by_lower = {n.lower(): n for n in names}
        if wanted in by_lower:
            return by_lower[wanted]
        contains = [n for low, n in by_lower.items() if wanted in low or low in wanted]
        if contains:
            return min(contains, key=len)
        close = difflib.get_close_matches(wanted, list(by_lower), n=1, cutoff=0.6)
        return by_lower[close[0]] if close else None

    def path(self, name: str) -> Path:
        return self.folder / f"{name}.txt"

    def _read(self, name: str) -> list[tuple[bool, str]]:
        items = []
        for line in self.path(name).read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\s*-\s*\[( |x)\]\s*(.+)$", line)
            if m:
                items.append((m.group(1) == "x", m.group(2).strip()))
        return items

    def _write(self, name: str, items: list[tuple[bool, str]]) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        lines = [name, "=" * len(name), f"(diperbarui {datetime.now():%d-%m-%Y %H:%M})", ""]
        lines += [f"- {DONE if done else OPEN} {text}" for done, text in items]
        self.path(name).write_text("\n".join(lines) + "\n", encoding="utf-8")

    # ----------------------------------------------------------- aksi
    def create(self, name: str, items: list[str]) -> tuple[str, bool]:
        """Buat daftar baru (atau tambahkan ke yang sudah ada). Kembalikan (nama, sudah_ada)."""
        existing = self.find(name)
        if existing:
            self.add(existing, items)
            return existing, True
        clean = _clean_name(name)
        self._write(clean, [(False, i.strip()) for i in items if i.strip()])
        return clean, False

    def add(self, name: str, items: list[str]) -> str:
        real = self.find(name)
        if real is None:
            return self.create(name, items)[0]
        current = self._read(real)
        have = {t.lower() for _, t in current}
        current += [(False, i.strip()) for i in items if i.strip() and i.strip().lower() not in have]
        self._write(real, current)
        return real

    def check(self, name: str, items: list[str], remove: bool = False) -> tuple[str | None, list[str]]:
        """Coret (tandai selesai) atau hapus item. Kembalikan (nama daftar, item yang kena)."""
        real = self.find(name)
        if real is None:
            return None, []
        current = self._read(real)
        hit: list[str] = []
        for wanted in items:
            texts = [t for _, t in current]
            match = _match_item(wanted, texts)
            if match is None:
                continue
            hit.append(match)
            idx = texts.index(match)
            if remove:
                current.pop(idx)
            else:
                current[idx] = (True, match)
        self._write(real, current)
        return real, hit

    def read(self, name: str) -> tuple[str | None, list[tuple[bool, str]]]:
        real = self.find(name)
        return (real, self._read(real)) if real else (None, [])

    def delete(self, name: str, to_trash=None) -> str | None:
        real = self.find(name)
        if real is None:
            return None
        if to_trash is None:
            from send2trash import send2trash as to_trash
        to_trash(str(self.path(real)))
        return real


def _match_item(wanted: str, texts: list[str]) -> str | None:
    w = wanted.strip().lower()
    lower = {t.lower(): t for t in texts}
    if w in lower:
        return lower[w]
    contains = [t for low, t in lower.items() if w in low or low in w]
    if contains:
        return contains[0]
    close = difflib.get_close_matches(w, list(lower), n=1, cutoff=0.6)
    return lower[close[0]] if close else None


def describe(name: str, items: list[tuple[bool, str]]) -> str:
    """Isi daftar untuk dibacakan Emma."""
    todo = [t for done, t in items if not done]
    done = [t for d, t in items if d]
    parts = [f"List '{name}': {len(todo)} open item(s)"]
    if todo:
        parts.append("open: " + "; ".join(todo))
    if done:
        parts.append("done: " + "; ".join(done))
    return ". ".join(parts)
