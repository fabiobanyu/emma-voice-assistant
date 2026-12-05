"""Kontrol Windows: volume (sistem & per aplikasi), tutup tab browser, tutup aplikasi."""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Callable, Iterable

BROWSERS = frozenset({"brave.exe", "chrome.exe", "msedge.exe", "firefox.exe", "opera.exe", "vivaldi.exe"})
_TARGETS = {
    "browser": BROWSERS, "youtube": BROWSERS, "brave": {"brave.exe"}, "chrome": {"chrome.exe"},
    "edge": {"msedge.exe"}, "firefox": {"firefox.exe"}, "spotify": {"spotify.exe"},
    "discord": {"discord.exe"}, "whatsapp": {"whatsapp.exe", "whatsapp.root.exe"},
    "steam": {"steam.exe", "steamwebhelper.exe"}, "vlc": {"vlc.exe"},
}
_SYSTEM = {"", "sistem", "system", "pc", "komputer", "laptop", "windows", "semua", "master", "speaker"}
PROTECTED = frozenset({"python.exe", "pythonw.exe", "explorer.exe", "dwm.exe", "csrss.exe", "winlogon.exe"})
DEFAULT_STEP = 10


def target_processes(target: str) -> frozenset[str] | None:
    """None = volume sistem; selain itu nama proses (exe) aplikasi yang dituju."""
    t = (target or "").strip().lower()
    if t in _SYSTEM:
        return None
    for key, names in _TARGETS.items():
        if key in t:
            return frozenset(names)
    stem = t.removesuffix(".exe").replace(" ", "")
    return frozenset({stem + ".exe"})


def new_level(current: int, action: str, percent: float | None) -> int:
    """Level baru 0..100. naik/turun: percent = besar perubahan (bawaan 10). atur: percent = nilai akhir."""
    if action == "atur":
        level = percent if percent is not None else current
    elif action == "naik":
        level = current + (percent or DEFAULT_STEP)
    elif action == "turun":
        level = current - (percent or DEFAULT_STEP)
    else:
        level = current
    return int(max(0, min(100, round(level))))


class PycawBackend:
    """Akses audio Windows lewat Core Audio (pycaw). Aman dipanggil dari thread mana pun."""

    @staticmethod
    def _com() -> None:
        try:
            import comtypes

            comtypes.CoInitialize()
        except OSError:
            pass  # sudah diinisialisasi di thread ini

    def get_master(self) -> int:
        self._com()
        from pycaw.pycaw import AudioUtilities

        return round(AudioUtilities.GetSpeakers().EndpointVolume.GetMasterVolumeLevelScalar() * 100)

    def set_master(self, level: int) -> None:
        self._com()
        from pycaw.pycaw import AudioUtilities

        ev = AudioUtilities.GetSpeakers().EndpointVolume
        ev.SetMute(0, None)
        ev.SetMasterVolumeLevelScalar(level / 100, None)

    def set_master_mute(self, mute: bool) -> None:
        self._com()
        from pycaw.pycaw import AudioUtilities

        AudioUtilities.GetSpeakers().EndpointVolume.SetMute(1 if mute else 0, None)

    def _sessions(self, names: Iterable[str]):
        self._com()
        from pycaw.pycaw import AudioUtilities

        wanted = {n.lower() for n in names}
        return [s for s in AudioUtilities.GetAllSessions() if s.Process and s.Process.name().lower() in wanted]

    def get_app(self, names: Iterable[str]) -> int | None:
        sessions = self._sessions(names)
        if not sessions:
            return None
        return round(max(s.SimpleAudioVolume.GetMasterVolume() for s in sessions) * 100)

    def set_app(self, names: Iterable[str], level: int) -> bool:
        sessions = self._sessions(names)
        for s in sessions:
            s.SimpleAudioVolume.SetMute(0, None)
            s.SimpleAudioVolume.SetMasterVolume(level / 100, None)
        return bool(sessions)

    def set_app_mute(self, names: Iterable[str], mute: bool) -> bool:
        sessions = self._sessions(names)
        for s in sessions:
            s.SimpleAudioVolume.SetMute(1 if mute else 0, None)
        return bool(sessions)


class VolumeControl:
    def __init__(self, backend=None, spotify=None) -> None:
        self._b = backend if backend is not None else PycawBackend()
        self._spotify = spotify

    def change(self, target: str, action: str, percent: float | None = None) -> tuple[str, int | None]:
        """Ubah volume. Kembalikan (status, level): status 'ok', 'muted', 'unmuted', atau 'not_found'."""
        names = target_processes(target)
        if names is None:
            if action in ("bisu", "suarakan"):
                self._b.set_master_mute(action == "bisu")
                return ("muted" if action == "bisu" else "unmuted"), None
            level = new_level(self._b.get_master(), action, percent)
            self._b.set_master(level)
            return "ok", level
        if action in ("bisu", "suarakan"):
            if self._b.set_app_mute(names, action == "bisu"):
                return ("muted" if action == "bisu" else "unmuted"), None
            return "not_found", None
        current = self._b.get_app(names)
        if current is not None:
            level = new_level(current, action, percent)
            self._b.set_app(names, level)
            return "ok", level
        if "spotify.exe" in names and self._spotify is not None:  # Spotify diputar di HP / perangkat lain
            try:
                level = new_level(self._spotify.get_volume(), action, percent)
                self._spotify.set_volume(level)
                return "ok", level
            except Exception:  # noqa: BLE001 - tidak ada perangkat aktif
                pass
        return "not_found", None


# ------------------------------------------------------------------ jendela (win32)

def _proc_name(pid: int) -> str:
    try:
        import psutil

        return psutil.Process(pid).name().lower()
    except Exception:  # noqa: BLE001 - proses sudah tutup / tanpa izin
        return ""


def list_windows() -> list[tuple[int, str, str]]:
    """Jendela aplikasi yang terlihat, urutan paling atas dulu: (hwnd, judul, nama proses)."""
    import win32gui
    import win32process

    found: list[tuple[int, str, str]] = []

    def cb(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd) or win32gui.GetWindow(hwnd, 4):  # GW_OWNER: bukan dialog anak
            return True
        title = win32gui.GetWindowText(hwnd)
        if not title:
            return True
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        found.append((hwnd, title, _proc_name(pid)))
        return True

    win32gui.EnumWindows(cb, None)
    return found


def _focus(hwnd: int) -> None:
    import win32con
    import win32gui

    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    _key(0x12)  # tekan Alt sebentar: syarat Windows agar SetForegroundWindow diizinkan
    try:
        win32gui.SetForegroundWindow(hwnd)
    except Exception:  # noqa: BLE001
        pass
    time.sleep(0.25)


def _key(vk: int, *mods: int) -> None:
    import ctypes

    u32 = ctypes.windll.user32
    for m in mods:
        u32.keybd_event(m, 0, 0, 0)
    u32.keybd_event(vk, 0, 0, 0)
    u32.keybd_event(vk, 0, 2, 0)
    for m in reversed(mods):
        u32.keybd_event(m, 0, 2, 0)


VK_CONTROL, VK_TAB, VK_W = 0x11, 0x09, 0x57
MAX_TABS = 60


class WindowControl:
    def __init__(
        self,
        windows: Callable[[], list[tuple[int, str, str]]] = list_windows,
        focus: Callable[[int], None] = _focus,
        key: Callable[..., None] = _key,
        title_of: Callable[[int], str] | None = None,
        post_close: Callable[[int], None] | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._windows = windows
        self._focus = focus
        self._key = key
        self._title_of = title_of or _title_of
        self._post_close = post_close or _post_close
        self._sleep = sleep

    def _browsers(self) -> list[tuple[int, str, str]]:
        return [w for w in self._windows() if w[2] in BROWSERS]

    def close_tab(self, query: str = "", count: int = 1, all_matching: bool = False) -> int:
        """Tutup tab browser. Tanpa query: tab aktif (count kali). Dengan query: tab yang judulnya memuat query."""
        browsers = self._browsers()
        if not browsers:
            return 0
        q = query.strip().lower()
        if not q:
            hwnd = browsers[0][0]
            self._focus(hwnd)
            for _ in range(max(1, count)):
                self._key(VK_W, VK_CONTROL)
                self._sleep(0.15)
            return max(1, count)
        closed = 0
        for hwnd, _title, _proc in browsers:
            self._focus(hwnd)
            seen = 0
            start = self._title_of(hwnd)
            while seen < MAX_TABS:
                title = self._title_of(hwnd)
                if not title:  # jendela tertutup (tab terakhir)
                    break
                if q in title.lower():
                    self._key(VK_W, VK_CONTROL)
                    self._sleep(0.3)
                    closed += 1
                    if not all_matching:
                        return closed
                    start = self._title_of(hwnd)
                    seen = 0
                    continue
                self._key(VK_TAB, VK_CONTROL)
                self._sleep(0.15)
                seen += 1
                if self._title_of(hwnd) == start:
                    break  # sudah memutari semua tab di jendela ini
        return closed

    def close_app(self, name: str) -> list[str]:
        """Tutup jendela aplikasi secara normal (seperti menekan X). Kembalikan nama proses yang ditutup."""
        n = name.strip().lower()
        names = target_processes(n) or frozenset()
        stem = n.removesuffix(".exe")
        closed: list[str] = []
        for hwnd, title, proc in self._windows():
            if proc in PROTECTED or not proc:
                continue
            if proc in names or (stem and stem.replace(" ", "") in proc):  # cocokkan nama proses, bukan judul
                self._post_close(hwnd)
                if proc not in closed:
                    closed.append(proc)
        return closed


def _title_of(hwnd: int) -> str:
    import win32gui

    try:
        return win32gui.GetWindowText(hwnd) if win32gui.IsWindow(hwnd) else ""
    except Exception:  # noqa: BLE001
        return ""


def _post_close(hwnd: int) -> None:
    import win32con
    import win32gui

    win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)


def available() -> bool:
    return sys.platform == "win32" and os.name == "nt"
