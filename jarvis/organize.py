"""Rapikan folder (mis. Downloads): pindahkan file ke subfolder per jenis. Tidak ada yang dihapus,
dan setiap rapikan dicatat agar bisa dibatalkan."""

from __future__ import annotations

import json
import os
import shutil
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

CATEGORIES = {
    "Gambar": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic", ".svg", ".ico", ".tif", ".tiff"},
    "Video": {".mp4", ".mkv", ".mov", ".avi", ".webm", ".flv", ".wmv", ".m4v"},
    "Audio": {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus"},
    "Dokumen": {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".md", ".csv", ".odt",
                ".rtf", ".epub", ".tex", ".json"},
    "Installer": {".exe", ".msi", ".msix", ".appx", ".apk"},
    "Arsip": {".zip", ".rar", ".7z", ".tar", ".gz", ".iso", ".bz2", ".xz"},
    "Kode": {".py", ".ipynb", ".js", ".ts", ".html", ".css", ".java", ".c", ".cpp", ".r", ".sql", ".sh", ".ps1"},
}
SKIP_EXT = {".crdownload", ".part", ".tmp", ".partial", ".download", ".opdownload"}
RECENT_S = 120  # file yang baru berubah (mungkin masih diunduh) dilewati


def category_of(name: str) -> str:
    ext = os.path.splitext(name)[1].lower()
    for cat, exts in CATEGORIES.items():
        if ext in exts:
            return cat
    return "Lainnya"


def plan(folder: Path | str, now: float | None = None) -> list[tuple[Path, Path]]:
    """(asal, tujuan) untuk setiap file di level teratas folder. Subfolder dibiarkan."""
    folder = Path(folder)
    now = now or time.time()
    moves = []
    for p in sorted(folder.iterdir()):
        try:
            if not p.is_file() or p.name.startswith(".") or p.suffix.lower() in SKIP_EXT:
                continue
            if p.name.lower() == "desktop.ini" or now - p.stat().st_mtime < RECENT_S:
                continue
        except OSError:
            continue
        moves.append((p, folder / category_of(p.name) / p.name))
    return moves


def summarize(moves: list[tuple[Path, Path]]) -> str:
    if not moves:
        return "Nothing to tidy: no loose files at the top of the folder."
    counts = Counter(dst.parent.name for _, dst in moves)
    return f"{len(moves)} file(s) would be moved into subfolders: " + ", ".join(f"{c} {n}" for n, c in counts.most_common())


def _free_name(dst: Path) -> Path:
    if not dst.exists():
        return dst
    i = 1
    while True:
        cand = dst.with_name(f"{dst.stem} ({i}){dst.suffix}")
        if not cand.exists():
            return cand
        i += 1


def apply(moves: list[tuple[Path, Path]], log_dir: Path | str) -> tuple[int, Path | None]:
    """Pindahkan file; simpan catatan pemindahan (JSON) untuk undo. Kembalikan (jumlah, path catatan)."""
    done: list[tuple[str, str]] = []
    for src, dst in moves:
        try:
            dst.parent.mkdir(exist_ok=True)
            target = _free_name(dst)
            shutil.move(str(src), str(target))
            done.append((str(src), str(target)))
        except OSError:
            continue  # file sedang dipakai
    if not done:
        return 0, None
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    log = log_dir / f"rapikan-{datetime.now():%Y%m%d-%H%M%S}.json"
    log.write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(done), log


def undo_last(log_dir: Path | str) -> int:
    """Kembalikan file dari rapikan terakhir ke tempat asalnya. Kembalikan jumlah file."""
    logs = sorted(Path(log_dir).glob("rapikan-*.json"))
    if not logs:
        return 0
    log = logs[-1]
    count = 0
    for src, dst in json.loads(log.read_text(encoding="utf-8")):
        try:
            if Path(dst).exists() and not Path(src).exists():
                shutil.move(dst, src)
                count += 1
                try:
                    Path(dst).parent.rmdir()  # hanya bila sudah kosong
                except OSError:
                    pass
        except OSError:
            continue
    log.rename(log.with_suffix(".dibatalkan"))
    return count
