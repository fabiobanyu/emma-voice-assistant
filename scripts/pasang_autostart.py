"""Pasang (atau hapus) Jarvis agar menyala otomatis saat login Windows.

Pasang:  python scripts/pasang_autostart.py
Hapus:   python scripts/pasang_autostart.py --hapus

Membuat shortcut "Jarvis.lnk" di folder Startup milik pengguna. Jarvis dijalankan dengan
pythonw.exe (tanpa jendela konsol) dari folder proyek ini.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
STARTUP = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
SHORTCUT = STARTUP / "Jarvis.lnk"


def _ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def install() -> None:
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.exists():
        pythonw = Path(sys.executable)
    script = (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut(" + _ps_quote(str(SHORTCUT)) + ");"
        "$s.TargetPath = " + _ps_quote(str(pythonw)) + ";"
        "$s.Arguments = '-m jarvis.main';"
        "$s.WorkingDirectory = " + _ps_quote(str(PROJECT)) + ";"
        "$s.Description = 'Jarvis voice assistant';"
        "$s.Save()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True)
    print(f"Jarvis akan menyala otomatis saat login. Shortcut: {SHORTCUT}")


def uninstall() -> None:
    if SHORTCUT.exists():
        SHORTCUT.unlink()
        print("Autostart Jarvis dihapus.")
    else:
        print("Autostart Jarvis belum terpasang.")


if __name__ == "__main__":
    uninstall() if "--hapus" in sys.argv else install()
