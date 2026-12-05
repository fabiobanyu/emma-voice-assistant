"""Orb transparan di pojok kanan bawah: layered window Windows (per-pixel alpha), tanpa browser.

Jendela tembus klik (tidak menghalangi), tidak muncul di taskbar, dan disembunyikan saat ada
aplikasi layar penuh (game/video) selama Jarvis sedang siaga.
"""

from __future__ import annotations

import ctypes
import sys
import threading
import time
from collections.abc import Callable

import numpy as np

from jarvis.overlay.render import Animator, render_orb
from jarvis.overlay.state import OverlayState, covers_monitor, should_hide, target_fps, FPS_IDLE

SIZE = 200
MARGIN = 12


def _work_area() -> tuple[int, int, int, int]:
    from ctypes import wintypes

    rect = wintypes.RECT()
    ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0)  # SPI_GETWORKAREA
    return rect.left, rect.top, rect.right, rect.bottom


def _foreground_is_fullscreen(own_hwnd: int) -> bool:
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    if not hwnd or hwnd == own_hwnd or hwnd in (user32.GetDesktopWindow(), user32.GetShellWindow()):
        return False
    cls = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(hwnd, cls, 64)
    if cls.value in ("Progman", "WorkerW"):  # desktop
        return False
    win = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(win))

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(info))
    m = info.rcMonitor
    return covers_monitor((win.left, win.top, win.right, win.bottom), (m.left, m.top, m.right, m.bottom))


class _LayeredSurface:
    """Bitmap 32-bit yang ditempel ke jendela dengan UpdateLayeredWindow."""

    def __init__(self, hwnd: int, x: int, y: int, size: int) -> None:
        from ctypes import wintypes

        self._hwnd, self._size = hwnd, size
        user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
        user32.GetDC.restype = ctypes.c_void_p
        user32.GetDC.argtypes = [ctypes.c_void_p]
        gdi32.CreateCompatibleDC.restype = ctypes.c_void_p
        gdi32.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
        gdi32.CreateDIBSection.restype = ctypes.c_void_p
        gdi32.CreateDIBSection.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint,
        ]
        gdi32.SelectObject.restype = ctypes.c_void_p
        gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        user32.UpdateLayeredWindow.argtypes = [
            wintypes.HWND, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
        ]

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                        ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
                        ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                        ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                        ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]

        class BLENDFUNCTION(ctypes.Structure):
            _fields_ = [("BlendOp", ctypes.c_byte), ("BlendFlags", ctypes.c_byte),
                        ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_byte)]

        header = BITMAPINFOHEADER()
        header.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        header.biWidth, header.biHeight = size, -size  # top-down
        header.biPlanes, header.biBitCount = 1, 32
        self._bits = ctypes.c_void_p()
        self._screen_dc = user32.GetDC(None)
        self._mem_dc = gdi32.CreateCompatibleDC(self._screen_dc)
        self._bitmap = gdi32.CreateDIBSection(self._mem_dc, ctypes.byref(header), 0, ctypes.byref(self._bits), None, 0)
        gdi32.SelectObject(self._mem_dc, self._bitmap)
        self._dst = wintypes.POINT(x, y)
        self._src = wintypes.POINT(0, 0)
        self._sz = wintypes.SIZE(size, size)
        self._blend = BLENDFUNCTION(0, 0, 255, 1)  # AC_SRC_OVER, AC_SRC_ALPHA

    def show(self, rgba_premultiplied: np.ndarray) -> None:
        bgra = np.ascontiguousarray(rgba_premultiplied[..., [2, 1, 0, 3]])
        ctypes.memmove(self._bits, bgra.ctypes.data, bgra.nbytes)
        ctypes.windll.user32.UpdateLayeredWindow(
            self._hwnd, self._screen_dc, ctypes.byref(self._dst), ctypes.byref(self._sz),
            self._mem_dc, ctypes.byref(self._src), 0, ctypes.byref(self._blend), 2,  # ULW_ALPHA
        )


def run_with_orb(state: OverlayState, app: Callable[[], None]) -> None:
    """Jalankan orb di thread utama; `app` (asisten) berjalan di thread lain. Kembali saat `app` selesai."""
    if sys.platform != "win32":
        app()
        return
    import tkinter as tk

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # koordinat piksel asli di layar ber-DPI tinggi
    except Exception:
        pass

    done = threading.Event()

    def background() -> None:
        try:
            app()
        finally:
            done.set()

    threading.Thread(target=background, daemon=True).start()

    left, top, right, bottom = _work_area()
    x, y = right - SIZE - MARGIN, bottom - SIZE - MARGIN
    root = tk.Tk()
    root.title("Jarvis Orb")
    root.overrideredirect(True)
    root.geometry(f"{SIZE}x{SIZE}+{x}+{y}")
    root.update_idletasks()
    hwnd = int(root.wm_frame(), 16)
    user32 = ctypes.windll.user32
    GWL_EXSTYLE = -20
    ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    # LAYERED | TRANSPARENT (tembus klik) | TOOLWINDOW (tanpa taskbar) | TOPMOST | NOACTIVATE
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex | 0x80000 | 0x20 | 0x80 | 0x8 | 0x08000000)
    user32.SetWindowPos(hwnd, -1, x, y, SIZE, SIZE, 0x0010 | 0x0040)  # HWND_TOPMOST, NOACTIVATE|SHOWWINDOW
    # Jangan ikut tertangkap saat share screen / rekam layar (Discord, OBS, Zoom, screenshot). Windows 10 2004+.
    if not user32.SetWindowDisplayAffinity(hwnd, 0x11):  # WDA_EXCLUDEFROMCAPTURE
        print("Peringatan: orb mungkin tetap terlihat saat share screen (Windows terlalu lama?)")
    try:
        surface = _LayeredSurface(hwnd, x, y, SIZE)
    except Exception as e:  # orb gagal: Jarvis tetap jalan tanpa tampilan
        print(f"Orb tidak bisa ditampilkan: {e}")
        root.destroy()
        done.wait()
        return

    anim = Animator()
    clock = {"last": time.monotonic(), "t": 0.0, "check": 0.0, "hidden": False, "fps": 0, "next": time.monotonic()}
    winmm = ctypes.windll.winmm

    def tick() -> None:
        if done.is_set():
            root.destroy()
            return
        now = time.monotonic()
        dt = min(0.1, now - clock["last"])
        clock["last"] = now
        clock["t"] += dt
        status = state.snapshot()
        if now - clock["check"] > 1.0:
            clock["check"] = now
            hide = should_hide(_foreground_is_fullscreen(hwnd), status["state"], status.get("mode", "normal"))
            if hide != clock["hidden"]:
                user32.ShowWindow(hwnd, 0 if hide else 4)  # SW_HIDE / SW_SHOWNOACTIVATE
                clock["hidden"] = hide
        if not clock["hidden"]:
            anim.step(status, dt)
            surface.show(render_orb(anim, clock["t"], SIZE))
        fps = FPS_IDLE if clock["hidden"] else target_fps(status["state"], anim.level)
        if fps != clock["fps"]:
            # Timer Windows default ~15,6 ms membuat after(16) jadi ~32 fps: minta resolusi 1 ms selama 60 fps.
            if fps > 30 and clock["fps"] <= 30:
                winmm.timeBeginPeriod(1)
            elif fps <= 30 and clock["fps"] > 30:
                winmm.timeEndPeriod(1)
            clock["fps"] = fps
        # Jadwal berdasarkan waktu bingkai berikutnya, bukan jeda tetap, agar waktu render tidak menurunkan fps.
        clock["next"] = max(clock["next"] + 1.0 / fps, time.monotonic())
        root.after(max(1, int((clock["next"] - time.monotonic()) * 1000)), tick)

    root.after(0, tick)
    root.mainloop()
