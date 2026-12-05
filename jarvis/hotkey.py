"""Hotkey global Windows: Ctrl+Alt+J (tidur/bangun) dan Ctrl+Alt+K (langsung bicara)."""

from __future__ import annotations

import sys
import threading
from collections.abc import Callable

MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x0001, 0x0002, 0x4000
WM_HOTKEY = 0x0312
HOTKEY_ID = 0x4A52  # "JR" — tiap hotkey punya thread sendiri, jadi id boleh sama


def start_hotkey(on_press: Callable[[], None], key: str = "J") -> bool:
    """Daftarkan Ctrl+Alt+<key> (huruf besar, atau " " untuk Space) di thread sendiri. False bila gagal (bukan Windows / sudah dipakai aplikasi lain)."""
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes

    registered = threading.Event()
    ok = {"value": False}

    def loop() -> None:
        user32 = ctypes.windll.user32
        ok["value"] = bool(user32.RegisterHotKey(None, HOTKEY_ID, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord(key)))
        registered.set()
        if not ok["value"]:
            return
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                try:
                    on_press()
                except Exception:  # hotkey tidak boleh mematikan thread
                    pass

    threading.Thread(target=loop, name="jarvis-hotkey", daemon=True).start()
    registered.wait(2.0)
    if not ok["value"]:
        name = "Space" if key == " " else key
        print(f"Hotkey Ctrl+Alt+{name} tidak bisa didaftarkan (mungkin dipakai aplikasi lain).")
    return ok["value"]
