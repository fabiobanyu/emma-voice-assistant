"""Scan PC: file sampah (temp, cache, crash dump, Recycle Bin), file besar, kemungkinan duplikat,
installer lama di Downloads, dan aplikasi yang ikut menyala saat startup.

Scan hanya MEMBACA. Pembersihan terpisah (`clean`) dan hanya untuk kategori yang aman.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import sys
import time
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from jarvis.pc import SKIP_DIRS

GB, MB = 1024**3, 1024**2
BIG_FILE = 1 * GB
DUP_MIN = 50 * MB
OLD_DAYS = 30
INSTALLER_EXT = {".exe", ".msi", ".zip", ".rar", ".7z", ".iso"}
CLEANABLE = ("temp", "cache_browser", "recycle_bin")
FULL_HASH_MAX = 2 * GB
GAME_DIRS = {"steamapps", "steamlibrary", "game", "games", "epic games", "riot games", "xboxgames"}
DOWNLOAD_DIRS = {"download", "downloads", "unduhan"}
SYSTEM_FILES = {"pagefile.sys", "hiberfil.sys", "swapfile.sys", "dumpstack.log.tmp"}


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def junk_locations(home: Path | str) -> list[tuple[str, str, str]]:
    """(kategori, label, path) lokasi sampah umum di Windows."""
    local = _env("LOCALAPPDATA", str(Path(home) / "AppData" / "Local"))
    temp = _env("TEMP", str(Path(local) / "Temp"))
    windir = _env("WINDIR", r"C:\Windows")
    locs = [
        ("temp", "File sementara (Temp)", temp),
        ("temp", "Crash dump aplikasi", str(Path(local) / "CrashDumps")),
        ("system", "Temp Windows", str(Path(windir) / "Temp")),
        ("system", "Unduhan Windows Update", str(Path(windir) / "SoftwareDistribution" / "Download")),
        ("system", "Laporan error Windows", str(Path(_env("PROGRAMDATA", r"C:\ProgramData")) / "Microsoft" / "Windows" / "WER")),
        ("dev", "Cache pip (Python)", str(Path(local) / "pip" / "Cache")),
        ("dev", "Cache npm", str(Path(local) / "npm-cache")),
    ]
    browsers = {
        "Brave": Path(local) / "BraveSoftware" / "Brave-Browser" / "User Data",
        "Chrome": Path(local) / "Google" / "Chrome" / "User Data",
        "Edge": Path(local) / "Microsoft" / "Edge" / "User Data",
    }
    for label, root in browsers.items():
        if not root.is_dir():
            continue
        for profile in root.iterdir():
            if profile.is_dir() and (profile.name == "Default" or profile.name.startswith("Profile")):
                for sub in ("Cache", "Code Cache", "GPUCache", "Service Worker/CacheStorage"):
                    locs.append(("cache_browser", f"Cache {label} ({profile.name})", str(profile / sub)))
    return locs


def folder_size(path: str, older_than_s: float = 0) -> tuple[int, int]:
    """(byte, jumlah file) di folder, rekursif; older_than_s > 0 hanya menghitung file yang lebih tua."""
    total = count = 0
    cutoff = time.time() - older_than_s
    stack = [path]
    while stack:
        try:
            with os.scandir(stack.pop()) as it:
                for e in it:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                        else:
                            st = e.stat(follow_symlinks=False)
                            if not older_than_s or st.st_mtime < cutoff:
                                total += st.st_size
                                count += 1
                    except OSError:
                        continue
        except OSError:
            continue
    return total, count


def recycle_bin_size() -> tuple[int, int]:
    if sys.platform != "win32":
        return 0, 0
    import ctypes

    class SHQUERYRBINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint32), ("i64Size", ctypes.c_int64), ("i64NumItems", ctypes.c_int64)]

    info = SHQUERYRBINFO(cbSize=ctypes.sizeof(SHQUERYRBINFO))
    if ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info)) != 0:
        return 0, 0
    return int(info.i64Size), int(info.i64NumItems)


def startup_apps(home: Path | str) -> list[str]:
    """Aplikasi yang ikut menyala saat login (registry Run + folder Startup)."""
    names: list[str] = []
    if sys.platform == "win32":
        import winreg

        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, r"Software\Microsoft\Windows\CurrentVersion\Run") as key:
                    i = 0
                    while True:
                        try:
                            names.append(winreg.EnumValue(key, i)[0])
                        except OSError:
                            break
                        i += 1
            except OSError:
                continue
    for folder in (
        Path(_env("APPDATA", str(Path(home) / "AppData" / "Roaming"))) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup",
        Path(_env("PROGRAMDATA", r"C:\ProgramData")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "StartUp",
    ):
        if folder.is_dir():
            names += [p.stem for p in folder.iterdir() if p.suffix.lower() in (".lnk", ".url", ".bat", ".exe")]
    return sorted(set(names), key=str.lower)


def _quick_hash(path: str, size: int) -> str:
    """Sidik cepat file besar: ukuran + 1 MB awal + 1 MB akhir."""
    h = hashlib.blake2b(str(size).encode(), digest_size=16)
    with open(path, "rb") as f:
        h.update(f.read(MB))
        if size > 2 * MB:
            f.seek(-MB, os.SEEK_END)
            h.update(f.read(MB))
    return h.hexdigest()


def _full_hash(path: str) -> str:
    h = hashlib.blake2b(digest_size=16)
    with open(path, "rb") as f:
        while chunk := f.read(4 * MB):
            h.update(chunk)
    return h.hexdigest()


def _confirm_same(paths: list[str], size: int) -> list[tuple[int, list[str]]]:
    """Cek seluruh isi (file sampai 2 GB) agar file berbeda yang kebetulan mirip tidak dianggap duplikat."""
    if size > FULL_HASH_MAX:
        return [(size, paths)]
    groups: dict[str, list[str]] = defaultdict(list)
    for p in paths:
        try:
            groups[_full_hash(p)].append(p)
        except OSError:
            continue
    return [(size, g) for g in groups.values() if len(g) > 1]


@dataclass
class ScanReport:
    started: datetime
    seconds: float = 0.0
    junk: list[tuple[str, str, str, int, int]] = field(default_factory=list)  # kategori, label, path, byte, file
    recycle: tuple[int, int] = (0, 0)
    big_files: list[tuple[int, float, str]] = field(default_factory=list)  # byte, mtime, path
    duplicates: list[tuple[int, list[str]]] = field(default_factory=list)
    old_installers: list[tuple[int, float, str]] = field(default_factory=list)
    startup: list[str] = field(default_factory=list)
    drives: list[tuple[str, int, int]] = field(default_factory=list)  # drive, free, total
    files_seen: int = 0

    def junk_bytes(self, categories: Iterable[str] | None = None) -> int:
        cats = set(categories) if categories else None
        return sum(b for c, _, _, b, _ in self.junk if cats is None or c in cats)

    def summary(self) -> str:
        """Ringkasan pendek dalam bahasa Inggris (Emma menerjemahkan bila perlu)."""
        safe = self.junk_bytes(("temp", "cache_browser")) + self.recycle[0]
        dup_waste = sum(size * (len(paths) - 1) for size, paths in self.duplicates)
        parts = [
            f"Scan finished in {self.seconds:.0f} s over {self.files_seen:,} files",
            f"safe-to-clean junk {safe / GB:.1f} GB (temp files {self.junk_bytes(['temp']) / GB:.1f} GB, "
            f"browser cache {self.junk_bytes(['cache_browser']) / GB:.1f} GB, Recycle Bin {self.recycle[0] / GB:.1f} GB)",
            f"Windows system junk {self.junk_bytes(['system']) / GB:.1f} GB (clean it with Disk Cleanup)",
            f"developer caches {self.junk_bytes(['dev']) / GB:.1f} GB",
            f"{len(self.big_files)} files over 1 GB" + (
                f", biggest {Path(self.big_files[0][2]).name} {self.big_files[0][0] / GB:.1f} GB" if self.big_files else ""),
            f"{len(self.duplicates)} likely duplicate groups wasting {dup_waste / GB:.1f} GB",
            f"{len(self.old_installers)} old installers or archives in Downloads "
            f"({sum(s for s, _, _ in self.old_installers) / GB:.1f} GB)",
            f"{len(self.startup)} apps start with Windows",
        ]
        parts += [f"drive {d} {free / GB:.0f} GB free of {total / GB:.0f} GB" for d, free, total in self.drives]
        return "; ".join(parts) + "."

    def markdown(self) -> str:
        def gb(b: int) -> str:
            return f"{b / GB:.2f} GB" if b >= GB else f"{b / MB:.0f} MB"

        def day(ts: float) -> str:
            return datetime.fromtimestamp(ts).strftime("%d-%m-%Y")

        out = [
            f"LAPORAN SCAN PC - {self.started:%d %B %Y, %H:%M}",
            "=" * 48,
            f"Lama scan: {self.seconds:.0f} detik, {self.files_seen:,} file diperiksa. Scan hanya membaca, tidak ada yang dihapus.",
            "",
            "SISA RUANG DRIVE",
        ]
        out += [f"  {d}  {gb(free)} kosong dari {gb(total)}" for d, free, total in self.drives]
        out += ["", "FILE SAMPAH (aman dibersihkan)"]
        groups = {"temp": "Temp & crash dump", "cache_browser": "Cache browser", "system": "Sistem Windows (pakai Disk Cleanup)", "dev": "Cache developer"}
        for cat, title in groups.items():
            rows = [(lbl, p, b, n) for c, lbl, p, b, n in self.junk if c == cat and b > 0]
            if not rows:
                continue
            out.append(f"  [{title}]  total {gb(sum(r[2] for r in rows))}")
            out += [f"    - {lbl}: {gb(b)} ({n:,} file)  {p}" for lbl, p, b, n in rows]
        out.append(f"  [Recycle Bin]  {gb(self.recycle[0])} ({self.recycle[1]:,} item)")
        out += ["", "FILE BESAR (lebih dari 1 GB, di luar folder game)"]
        out += [f"  - {gb(s)}  {day(t)}  {p}" for s, t, p in self.big_files] or ["  (tidak ada)"]
        out += ["", "KEMUNGKINAN DUPLIKAT (ukuran & isi awal-akhir sama; cek dulu sebelum menghapus)"]
        for size, paths in self.duplicates:
            out.append(f"  - {gb(size)} x {len(paths)}:")
            out += [f"      {p}" for p in paths]
        if not self.duplicates:
            out.append("  (tidak ada)")
        out += ["", f"INSTALLER / ARSIP LAMA DI FOLDER DOWNLOAD (lebih dari {OLD_DAYS} hari)"]
        out += [f"  - {gb(s)}  {day(t)}  {p}" for s, t, p in self.old_installers] or ["  (tidak ada)"]
        out += ["", "APLIKASI YANG MENYALA SAAT STARTUP (matikan yang tidak perlu di Task Manager > Startup apps)"]
        out += [f"  - {n}" for n in self.startup] or ["  (tidak ada)"]
        out += ["", "Cara membersihkan: bilang \"Hey Emma, bersihkan file temp\" / \"bersihkan cache browser\" /",
                "\"kosongkan recycle bin\". File besar & duplikat hapus sendiri setelah dicek."]
        return "\n".join(out) + "\n"


def scan(
    home: Path | str,
    roots: Iterable[str],
    progress: Callable[[int], None] | None = None,
    now: float | None = None,
) -> ScanReport:
    t0 = time.monotonic()
    now = now or time.time()
    report = ScanReport(started=datetime.fromtimestamp(now))
    for cat, label, path in junk_locations(home):
        if os.path.isdir(path):
            size, count = folder_size(path, older_than_s=86400 if cat == "temp" else 0)
            report.junk.append((cat, label, path, size, count))
    report.recycle = recycle_bin_size()

    by_size: dict[int, list[str]] = defaultdict(list)
    big: list[tuple[int, float, str]] = []
    stack = [r for r in roots if os.path.isdir(r)]
    while stack:
        folder = stack.pop()
        try:
            with os.scandir(folder) as it:
                for e in it:
                    if e.name.startswith("$") or e.name in SKIP_DIRS or e.name.lower() in SYSTEM_FILES:
                        continue
                    try:
                        if e.is_dir(follow_symlinks=False):
                            if not e.name.startswith("."):
                                stack.append(e.path)
                            continue
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    report.files_seen += 1
                    if progress and report.files_seen % 20000 == 0:
                        progress(report.files_seen)
                    size = st.st_size
                    parts = set(folder.lower().replace("/", "\\").split("\\"))
                    game = bool(parts & GAME_DIRS)  # data game memang besar & dibutuhkan game-nya
                    if size >= BIG_FILE and not game:
                        big.append((size, st.st_mtime, e.path))
                    if size >= DUP_MIN and not game:
                        by_size[size].append(e.path)
                    if (parts & DOWNLOAD_DIRS
                            and os.path.splitext(e.name)[1].lower() in INSTALLER_EXT
                            and now - st.st_mtime > OLD_DAYS * 86400):
                        report.old_installers.append((size, st.st_mtime, e.path))
        except OSError:
            continue
    report.big_files = sorted(big, reverse=True)[:25]
    for size, paths in sorted(by_size.items(), reverse=True):
        if len(paths) < 2:
            continue
        groups: dict[str, list[str]] = defaultdict(list)
        for p in paths:
            try:
                groups[_quick_hash(p, size)].append(p)
            except OSError:
                continue
        for g in groups.values():
            if len(g) > 1:
                report.duplicates += _confirm_same(g, size)
    report.duplicates = report.duplicates[:20]
    report.old_installers.sort(reverse=True)
    report.startup = startup_apps(home)
    for d in "CDEFGHIJ":
        root = f"{d}:\\"
        if os.path.isdir(root):
            u = shutil.disk_usage(root)
            report.drives.append((f"{d}:", u.free, u.total))
    report.seconds = time.monotonic() - t0
    return report


def clean(category: str, home: Path | str, empty_bin: Callable[[], None] | None = None) -> tuple[int, int]:
    """Bersihkan satu kategori aman. Kembalikan (byte dibebaskan, file dihapus). File yang terkunci dilewati."""
    if category == "recycle_bin":
        size, count = recycle_bin_size()
        (empty_bin or _empty_recycle_bin)()
        return size, count
    if category not in ("temp", "cache_browser"):
        raise ValueError(f"Kategori tidak dikenal: {category}")
    freed = removed = 0
    cutoff = time.time() - (86400 if category == "temp" else 0)  # temp: hanya yang lebih tua dari sehari
    for cat, _label, path in junk_locations(home):
        if cat != category or not os.path.isdir(path):
            continue
        for dirpath, _dirs, files in os.walk(path, topdown=False):
            for name in files:
                fp = os.path.join(dirpath, name)
                try:
                    st = os.stat(fp)
                    if st.st_mtime >= cutoff:
                        continue
                    os.remove(fp)
                    freed += st.st_size
                    removed += 1
                except OSError:
                    continue  # sedang dipakai aplikasi
            if dirpath != path:
                try:
                    os.rmdir(dirpath)  # hanya bila sudah kosong
                except OSError:
                    pass
    return freed, removed


def _empty_recycle_bin() -> None:
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x1 | 0x2 | 0x4)  # tanpa dialog, progres, suara


def report_dir(home: Path | str) -> Path:
    return Path(home) / "Documents" / "Emma" / "Laporan"
