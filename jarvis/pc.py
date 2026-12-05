"""Akses PC Windows: indeks nama file, folder umum, pencarian Explorer/Windows, ketik, clipboard, info sistem."""

from __future__ import annotations

import heapq
import os
import re
import sys
import threading
import time
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import quote

SKIP_DIRS = {
    "node_modules", "__pycache__", "site-packages", "venv", "env", "AppData", "CrossDevice",
    "$RECYCLE.BIN", "System Volume Information", "Windows", "Program Files", "Program Files (x86)",
    "ProgramData", "dist", "build",
}
INDEX_FILE = Path("logs") / "indeks_file.txt"


def _words(text: str) -> str:
    return re.sub(r"[\W_]+", " ", text.lower()).strip()


class FileIndex:
    """Daftar nama file & folder di disk (bukan di RAM). Dibangun ulang berkala di latar belakang."""

    def __init__(self, roots: Sequence[Path | str], index_path: Path = INDEX_FILE) -> None:
        self.roots = [str(r) for r in roots]
        self.index_path = Path(index_path)

    def build(self) -> int:
        tmp = self.index_path.with_suffix(".tmp")
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        count = 0
        with open(tmp, "w", encoding="utf-8", errors="replace") as out:
            stack = [r for r in self.roots if os.path.isdir(r)]
            while stack:
                folder = stack.pop()
                try:
                    with os.scandir(folder) as entries:
                        for e in entries:
                            if e.name.startswith((".", "$")) or e.name in SKIP_DIRS:
                                continue
                            try:
                                is_dir = e.is_dir(follow_symlinks=False)
                                mtime = e.stat(follow_symlinks=False).st_mtime
                            except OSError:
                                continue
                            if is_dir:
                                stack.append(e.path)
                            out.write(f"{'d' if is_dir else 'f'}\t{mtime:.0f}\t{e.path}\n")
                            count += 1
                except OSError:  # folder terkunci / tanpa izin
                    continue
        os.replace(tmp, self.index_path)
        return count

    def search(self, query: str, kind: str = "any", limit: int = 5) -> list[str]:
        """Path paling cocok: nama persis > awalan > semua kata; bila tak ada, sebagian besar kata. Terbaru dulu."""
        tokens = _words(query).split()
        if not tokens or not self.index_path.exists():
            return []
        phrase = " ".join(tokens)
        full: list[tuple[float, float, str]] = []
        partial: list[tuple[float, float, str]] = []
        with open(self.index_path, encoding="utf-8", errors="replace") as f:
            for line in f:
                typ, mtime, path = line.rstrip("\n").split("\t", 2)
                if (kind == "file" and typ != "f") or (kind == "folder" and typ != "d"):
                    continue
                name = os.path.basename(path)
                stem = _words(os.path.splitext(name)[0] if typ == "f" else name)
                hits = sum(t in stem for t in tokens)
                if hits == len(tokens):
                    score = 3 if stem == phrase else 2 if stem.startswith(phrase) else 1
                    full.append((score, float(mtime), path))
                elif not full and hits * 2 >= len(tokens) and hits > 0:
                    partial.append((hits / len(tokens), float(mtime), path))
        best = heapq.nlargest(limit, full or partial)
        return [p for _, _, p in best]

    def start_background(self, interval_s: float = 3600.0) -> threading.Thread:
        """Bangun indeks bila belum ada/kedaluwarsa, lalu perbarui tiap interval_s."""

        def loop() -> None:
            while True:
                age = time.time() - self.index_path.stat().st_mtime if self.index_path.exists() else interval_s
                if age >= interval_s:
                    try:
                        self.build()
                    except OSError:
                        pass
                    age = 0
                time.sleep(max(60.0, interval_s - age))

        t = threading.Thread(target=loop, name="indeks-file", daemon=True)
        t.start()
        return t


_FOLDERS = {
    "Downloads": ("downloads", "download", "unduhan"),
    "Documents": ("documents", "document", "dokumen", "my documents"),
    "Desktop": ("desktop",),
    "Pictures": ("pictures", "picture", "gambar", "foto", "photos"),
    "Videos": ("videos", "video"),
    "Music": ("music", "musik", "lagu"),
}


def known_folder(name: str, home: Path | str) -> str | None:
    """Path folder umum dari namanya (Indonesia/Inggris), drive, atau This PC; None bila bukan folder umum."""
    n = _words(name)
    n = re.sub(r"^(folder|direktori)\s+", "", n)
    home = str(home)
    sep = "\\" if "\\" in home else os.sep
    for folder, aliases in _FOLDERS.items():
        if n in aliases:
            return home.rstrip("\\/") + sep + folder
    if n in ("this pc", "my computer", "komputer", "komputer ini", "file explorer", "explorer"):
        return "shell:MyComputerFolder"
    m = re.fullmatch(r"(?:drive|disk|disc|local disk|partisi)\s+([a-z])", n)
    if m:
        return f"{m.group(1).upper()}:\\"
    return None


def explorer_search_uri(query: str, locations: Sequence[str]) -> str:
    """URI search-ms: membuka jendela pencarian File Explorer di lokasi-lokasi tertentu."""
    crumbs = "".join(f"&crumb=location:{quote(loc, safe='')}" for loc in locations)
    return f"search-ms:query={quote(query, safe='')}{crumbs}"


def default_roots(home: Path | str) -> list[str]:
    """Folder pengguna + semua drive selain C: (C: berisi Windows & program)."""
    roots = [str(home)]
    if sys.platform == "win32":
        roots += [f"{d}:\\" for d in "DEFGHIJ" if os.path.isdir(f"{d}:\\")]
    return roots


# ---------------------------------------------------------------- aksi Windows (ctypes)

VK_LWIN, VK_D, VK_S, VK_SNAPSHOT = 0x5B, 0x44, 0x53, 0x2C


def _combo(*vks: int) -> None:
    import ctypes

    user32 = ctypes.windll.user32
    for vk in vks:
        user32.keybd_event(vk, 0, 0, 0)
    for vk in reversed(vks):
        user32.keybd_event(vk, 0, 2, 0)  # KEYEVENTF_KEYUP


class PcActions:
    """Aksi nyata di Windows. Setiap metode aman dipanggil dari thread mana pun."""

    def open_path(self, path: str) -> None:
        import subprocess

        if path.startswith("shell:") or os.path.isdir(path):
            subprocess.Popen(["explorer", path])
        else:
            os.startfile(path)  # type: ignore[attr-defined]  # Windows: buka dengan aplikasi bawaan

    def type_text(self, text: str) -> None:
        """Ketik teks ke jendela yang sedang aktif (Unicode, tanpa menyentuh clipboard)."""
        import ctypes
        from ctypes import wintypes

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

        class _U(ctypes.Union):
            _fields_ = [("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]

        class INPUT(ctypes.Structure):
            _fields_ = [("type", wintypes.DWORD), ("u", _U)]

        KEYEVENTF_UNICODE, KEYEVENTF_KEYUP = 0x0004, 0x0002
        events = []
        for ch in text.replace("\r\n", "\n"):
            if ch == "\n":
                ch = "\r"
            data = ch.encode("utf-16-le")
            for i in range(0, len(data), 2):  # karakter di luar BMP = dua unit UTF-16
                code = int.from_bytes(data[i : i + 2], "little")
                for flags in (KEYEVENTF_UNICODE, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP):
                    events.append(INPUT(type=1, u=_U(ki=KEYBDINPUT(0, code, flags, 0, 0))))
        if events:
            arr = (INPUT * len(events))(*events)
            ctypes.windll.user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))

    def windows_search(self, query: str) -> None:
        _combo(VK_LWIN, VK_S)
        time.sleep(0.8)
        self.type_text(query)

    def read_clipboard(self) -> str:
        import ctypes

        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        user32.GetClipboardData.restype = ctypes.c_void_p
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalLock.argtypes = kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        if not user32.OpenClipboard(None):
            return ""
        try:
            handle = user32.GetClipboardData(13)  # CF_UNICODETEXT
            if not handle:
                return ""
            ptr = kernel32.GlobalLock(handle)
            try:
                return ctypes.wstring_at(ptr) if ptr else ""
            finally:
                kernel32.GlobalUnlock(handle)
        finally:
            user32.CloseClipboard()

    def set_clipboard(self, text: str) -> None:
        from jarvis.tools import _set_clipboard

        _set_clipboard(text)

    def lock(self) -> None:
        import ctypes

        ctypes.windll.user32.LockWorkStation()

    def screenshot(self) -> None:
        _combo(VK_LWIN, VK_SNAPSHOT)  # tersimpan di Pictures\Screenshots

    def show_desktop(self) -> None:
        _combo(VK_LWIN, VK_D)

    def system_info(self) -> str:
        import ctypes
        import shutil
        from ctypes import wintypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        mem = MEMORYSTATUSEX(dwLength=ctypes.sizeof(MEMORYSTATUSEX))
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem))
        gb = 1024**3
        parts = [f"RAM used {(mem.ullTotalPhys - mem.ullAvailPhys) / gb:.1f} of {mem.ullTotalPhys / gb:.1f} GB"]

        def times() -> tuple[int, int]:
            idle, kernel, user = (wintypes.FILETIME() for _ in range(3))
            ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user))
            as_int = lambda ft: (ft.dwHighDateTime << 32) | ft.dwLowDateTime  # noqa: E731
            return as_int(idle), as_int(kernel) + as_int(user)

        i1, t1 = times()
        time.sleep(0.5)
        i2, t2 = times()
        if t2 > t1:
            parts.append(f"CPU {100 * (1 - (i2 - i1) / (t2 - t1)):.0f}% busy")
        for d in "CDEFGHIJ":
            root = f"{d}:\\"
            if os.path.isdir(root):
                u = shutil.disk_usage(root)
                parts.append(f"drive {d}: {u.free / gb:.0f} GB free of {u.total / gb:.0f} GB")

        class POWER(ctypes.Structure):
            _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte),
                        ("BatteryLifePercent", ctypes.c_byte), ("SystemStatusFlag", ctypes.c_byte),
                        ("BatteryLifeTime", wintypes.DWORD), ("BatteryFullLifeTime", wintypes.DWORD)]

        power = POWER()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(power)) and power.BatteryFlag & 128 == 0:
            parts.append(f"battery {power.BatteryLifePercent}%")
        ctypes.windll.kernel32.GetTickCount64.restype = ctypes.c_ulonglong
        hours = ctypes.windll.kernel32.GetTickCount64() / 3_600_000
        parts.append(f"PC on for {hours:.1f} hours")
        return "; ".join(parts)
