"""Tangan asisten: aplikasi, Spotify, YouTube, Google Drive/Calendar, dan tombol media di Windows."""

from __future__ import annotations

import difflib
import json
import subprocess
import sys
import threading
import time
import re
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote, quote_plus, urlencode

from google.genai import types

from jarvis.pc import default_roots, explorer_search_uri, known_folder

MEDIA_KEYS = {
    "play_pause": 0xB3,
    "next": 0xB0,
    "previous": 0xB1,
    "volume_up": 0xAF,
    "volume_down": 0xAE,
    "mute": 0xAD,
}
VOLUME_STEPS = 5  # satu perintah volume = 5 ketukan (sekitar 10%)

PHRASES = {
    "English": {
        "opened": "Done, {app} is open.",
        "not_found": "Hmm, I couldn't find an app called {name}.",
        "spotify": "Pulling up {q} on Spotify, just hit play.",
        "spotify_playing": "Now playing {title}. Enjoy!",
        "google": "Opening Google for {q}.",
        "youtube": "Here's {q} on YouTube.",
        "yt_play": "Playing {q} on YouTube.",
        "yt_live": "{ch} is live right now, opening the stream!",
        "yt_latest": "{ch} isn't live, so here's their latest video.",
        "yt_channel": "Here's {ch}'s channel.",
        "yt_search": "I couldn't pin down {ch}'s channel, so here are the search results.",
        "drive": "Opening Google Drive for {q}.",
        "drive_home": "Here's your Google Drive.",
        "calendar": "Here's your Google Calendar.",
        "event": "The event form for {t} is ready. Check it and hit Save.",
        "file_opened": "Opened {name}.",
        "file_none": "No file matched {q} in my index, so I opened a File Explorer search for it.",
        "folder_opened": "Opened the {name} folder.",
        "path_opened": "Opened it.",
        "win_search": "Searching Windows for {q}.",
        "explorer_search": "Searching File Explorer for {q}.",
        "settings": "Opening {p} settings.",
        "typed": "Typed it.",
        "copied": "Copied to your clipboard.",
        "locked": "Locking the PC.",
        "screenshot": "Screenshot saved in your Screenshots folder.",
        "desktop": "Here's your desktop.",
        "reminder": "Okay, I'll remind you in {m} minutes.",
        "clipboard_empty": "The clipboard has no text.",
        "media": "Done.",
        "unknown": "Sorry, I can't do that yet.",
        "claude": "Your prompt is in Claude. Check it and hit Enter when you're ready.",
        "claude_clip": "I couldn't open Claude, but the prompt is on your clipboard. Just paste it.",
        "vol": "{t} volume is at {v} percent now.",
        "vol_muted": "{t} is muted.",
        "vol_unmuted": "{t} sound is back on.",
        "vol_none": "{t} isn't playing any sound right now, so there's nothing to adjust.",
        "tab_closed": "Closed {n} tab(s).",
        "tab_none": "I couldn't find a browser tab like that.",
        "app_closed": "Closed {apps}.",
        "app_none": "{name} doesn't seem to be open.",
        "scan_start": "On it! I'm scanning your drives now, it takes about two minutes. I'll tell you when it's done.",
        "scan_busy": "I'm still scanning, hang on a bit.",
        "scan_done": "Scan done! You can safely free about {safe} gigabytes. I also found {big} big files and "
        "{dup} sets of duplicates. The full report is open in Notepad.",
        "scan_fail": "Sorry, the scan ran into a problem.",
        "list_new": "Made your {n} list with {k} item(s).",
        "list_added": "Added to your {n} list.",
        "list_checked": "Crossed off {items} from {n}.",
        "list_removed": "Removed {items} from {n}.",
        "list_none": "I don't have a list called {n}.",
        "list_opened": "Here's your {n} list.",
        "list_deleted": "Deleted the {n} list. It's in the Recycle Bin if you change your mind.",
        "cheatsheet": "I opened the full command list in Notepad.",
        "focus_start": "Focus mode for {m} minutes, go! I muted Discord and I'll stay quiet until the break.",
        "focus_break": "Nice work, focus session {n} is done! Take a {b} minute break, stretch and drink some water.",
        "focus_end": "Break's over! Say Hey Emma, start focus, when you're ready for the next round.",
        "focus_stop": "Focus mode stopped. Discord sound is back on.",
        "focus_none": "There's no focus session running.",
        "noted": "Noted!",
        "notes_opened": "Here are your notes.",
        "power_set": "Okay, the PC will {a} in {m}. Say Hey Emma, cancel, if you change your mind.",
        "power_cancel": "Cancelled, the PC stays on.",
        "power_none": "There was nothing scheduled, but I made sure nothing is.",
        "tidy_done": "Done, I moved {n} files into folders. Say Hey Emma, undo tidy, to put them back.",
        "tidy_undo": "Put {n} files back where they were.",
        "tidy_none": "There's nothing to undo.",
        "preset_done": "{p} mode is ready! I opened {items}.",
        "preset_none": "I don't have a preset called {p}. You have: {all}. I opened the preset file so you can add it.",
        "wa_ready": "Your message to {n} is ready in WhatsApp. Check it and press Enter to send.",
        "wa_clip": "I don't have {n} in your contacts, so the message is on your clipboard and WhatsApp is open. "
        "Pick the chat and paste it.",
        "contacts_opened": "I opened your contacts file. Add names and numbers there.",
    },
    "Indonesian": {
        "opened": "Oke, {app} sudah dibuka.",
        "not_found": "Hmm, aku nggak nemu aplikasi bernama {name}.",
        "spotify": "Aku buka {q} di Spotify, tinggal pencet play ya.",
        "spotify_playing": "Memutar {title}. Selamat menikmati!",
        "google": "Aku bukain Google buat {q}.",
        "youtube": "Ini {q} di YouTube.",
        "yt_play": "Aku putar {q} di YouTube.",
        "yt_live": "{ch} lagi live sekarang, aku bukain streamnya!",
        "yt_latest": "{ch} lagi nggak live, jadi aku putar video terbarunya.",
        "yt_channel": "Ini channel {ch}.",
        "yt_search": "Aku belum nemu channel {ch}, jadi ini hasil pencariannya.",
        "drive": "Aku cariin {q} di Google Drive.",
        "drive_home": "Ini Google Drive kamu.",
        "calendar": "Ini Google Calendar kamu.",
        "event": "Form acara {t} sudah siap. Cek dulu lalu tekan Save ya.",
        "file_opened": "Aku buka {name}.",
        "file_none": "Aku belum nemu {q} di indeks, jadi aku bukain pencarian File Explorer.",
        "folder_opened": "Folder {name} sudah dibuka.",
        "path_opened": "Sudah aku buka.",
        "win_search": "Aku cari {q} di Windows.",
        "explorer_search": "Aku cari {q} di File Explorer.",
        "settings": "Aku buka pengaturan {p}.",
        "typed": "Sudah aku ketik.",
        "copied": "Sudah aku salin ke clipboard.",
        "locked": "Aku kunci PC-nya.",
        "screenshot": "Screenshot tersimpan di folder Screenshots.",
        "desktop": "Ini desktop kamu.",
        "reminder": "Oke, aku ingatkan {m} menit lagi.",
        "clipboard_empty": "Clipboard-nya nggak berisi teks.",
        "media": "Siap.",
        "unknown": "Maaf, aku belum bisa melakukan itu.",
        "claude": "Prompt-nya sudah ada di Claude. Cek dulu, lalu tekan Enter kalau sudah siap.",
        "claude_clip": "Aku nggak bisa buka Claude, tapi prompt-nya sudah di clipboard. Tinggal paste ya.",
        "vol": "Volume {t} sekarang {v} persen.",
        "vol_muted": "{t} sudah di-mute.",
        "vol_unmuted": "Suara {t} sudah nyala lagi.",
        "vol_none": "{t} lagi nggak bunyi, jadi belum ada yang bisa diatur.",
        "tab_closed": "Sudah aku tutup {n} tab.",
        "tab_none": "Aku nggak nemu tab browser yang itu.",
        "app_closed": "{apps} sudah aku tutup.",
        "app_none": "{name} kayaknya lagi nggak kebuka.",
        "scan_start": "Siap! Aku scan semua drive sekarang, kira-kira dua menit. Nanti aku kabari ya.",
        "scan_busy": "Aku masih scan, tunggu sebentar ya.",
        "scan_done": "Scan selesai! Ada sekitar {safe} giga yang aman dibersihkan. Aku juga nemu {big} file besar "
        "dan {dup} kelompok file duplikat. Laporan lengkapnya sudah kebuka di Notepad.",
        "scan_fail": "Maaf, scan-nya kena masalah.",
        "list_new": "Daftar {n} sudah dibuat, isinya {k} item.",
        "list_added": "Sudah aku tambahin ke daftar {n}.",
        "list_checked": "{items} sudah aku coret dari {n}.",
        "list_removed": "{items} sudah aku hapus dari {n}.",
        "list_none": "Aku nggak punya daftar bernama {n}.",
        "list_opened": "Ini daftar {n} kamu.",
        "list_deleted": "Daftar {n} sudah dihapus, masih ada di Recycle Bin kalau berubah pikiran.",
        "cheatsheet": "Daftar perintah lengkapnya sudah aku buka di Notepad.",
        "focus_start": "Mode fokus {m} menit, gas! Discord aku mute dan aku diam sampai waktunya istirahat.",
        "focus_break": "Mantap, sesi fokus ke-{n} selesai! Istirahat {b} menit, peregangan dan minum air dulu.",
        "focus_end": "Istirahat selesai! Bilang Hey Emma, mulai fokus, kalau sudah siap ronde berikutnya.",
        "focus_stop": "Mode fokus dihentikan. Suara Discord sudah nyala lagi.",
        "focus_none": "Lagi nggak ada sesi fokus.",
        "noted": "Sudah aku catat!",
        "notes_opened": "Ini catatan kamu.",
        "power_set": "Oke, PC akan {a} dalam {m}. Bilang Hey Emma, batalin, kalau berubah pikiran.",
        "power_cancel": "Dibatalkan, PC tetap nyala.",
        "power_none": "Tadi nggak ada jadwal, tapi sudah aku pastikan kosong.",
        "tidy_done": "Beres, {n} file sudah aku pindah ke folder-folder. Bilang Hey Emma, batalin rapikan, untuk mengembalikan.",
        "tidy_undo": "{n} file sudah aku kembalikan ke tempat semula.",
        "tidy_none": "Nggak ada yang bisa dibatalkan.",
        "preset_done": "Mode {p} siap! Aku sudah buka {items}.",
        "preset_none": "Aku belum punya preset {p}. Yang ada: {all}. File presetnya aku buka supaya bisa kamu tambah.",
        "wa_ready": "Pesan untuk {n} sudah siap di WhatsApp. Cek dulu lalu tekan Enter untuk kirim.",
        "wa_clip": "{n} belum ada di kontak, jadi pesannya aku taruh di clipboard dan WhatsApp sudah kebuka. "
        "Pilih chatnya lalu paste ya.",
        "contacts_opened": "File kontak sudah aku buka. Tambahkan nama dan nomornya di situ.",
    },
}


def _list_start_apps() -> dict[str, str]:
    """Daftar aplikasi di Start Menu Windows: nama -> AppID."""
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command", "Get-StartApps | ConvertTo-Json -Compress"],
        capture_output=True,
        text=True,
        timeout=30,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ).stdout
    data = json.loads(out or "[]")
    if isinstance(data, dict):
        data = [data]
    return {item["Name"]: item["AppID"] for item in data if item.get("Name") and item.get("AppID")}


def _launch_app_id(app_id: str) -> None:
    subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app_id}"])


def _press_key(vk: int) -> None:
    if sys.platform != "win32":
        return
    import ctypes

    user32 = ctypes.windll.user32
    user32.keybd_event(vk, 0, 0, 0)
    user32.keybd_event(vk, 0, 2, 0)  # KEYEVENTF_KEYUP


def _set_clipboard(text: str) -> None:
    """Salin teks Unicode ke clipboard Windows."""
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes

    k32, u32 = ctypes.windll.kernel32, ctypes.windll.user32
    k32.GlobalAlloc.restype = ctypes.c_void_p
    k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    k32.GlobalLock.restype = ctypes.c_void_p
    k32.GlobalLock.argtypes = [ctypes.c_void_p]
    k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    u32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
    data = text.encode("utf-16-le") + b"\x00\x00"
    for _ in range(10):
        if u32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        raise OSError("Clipboard sedang dipakai aplikasi lain")
    try:
        u32.EmptyClipboard()
        handle = k32.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
        ptr = k32.GlobalLock(handle)
        ctypes.memmove(ptr, data, len(data))
        k32.GlobalUnlock(handle)
        u32.SetClipboardData(13, handle)  # CF_UNICODETEXT
    finally:
        u32.CloseClipboard()


def _paste_into(title_part: str, timeout_s: float = 12.0) -> bool:
    """Tunggu jendela yang judulnya memuat title_part aktif, lalu tekan Ctrl+V. True bila berhasil."""
    if sys.platform != "win32":
        return False
    import ctypes

    u32 = ctypes.windll.user32
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        hwnd = u32.GetForegroundWindow()
        buf = ctypes.create_unicode_buffer(256)
        u32.GetWindowTextW(hwnd, buf, 256)
        if title_part.lower() in buf.value.lower():
            time.sleep(1.5)  # beri waktu aplikasi menaruh kursor di kolom ketik
            u32.keybd_event(0x11, 0, 0, 0)  # Ctrl
            u32.keybd_event(0x56, 0, 0, 0)  # V
            u32.keybd_event(0x56, 0, 2, 0)
            u32.keybd_event(0x11, 0, 2, 0)
            return True
        time.sleep(0.25)
    return False


def _open_url(url: str) -> None:
    if sys.platform == "win32":
        import os

        os.startfile(url)  # noqa: S606 - membuka URL/URI dengan aplikasi bawaan
    else:
        import webbrowser

        webbrowser.open(url)


class AppLauncher:
    def __init__(
        self,
        list_apps: Callable[[], dict[str, str]] = _list_start_apps,
        launch: Callable[[str], None] = _launch_app_id,
    ) -> None:
        self._list_apps = list_apps
        self._launch = launch
        self._apps: dict[str, str] | None = None

    def _get_apps(self) -> dict[str, str]:
        if self._apps is None:
            apps = self._list_apps()
            self._apps = {n: a for n, a in apps.items() if not a.lower().startswith(("http://", "https://"))}
        return self._apps

    def find(self, name: str) -> str | None:
        apps = self._get_apps()
        wanted = name.casefold().strip()
        by_lower = {n.casefold(): n for n in apps}
        if wanted in by_lower:
            return by_lower[wanted]
        starts = [n for low, n in by_lower.items() if low.startswith(wanted)]
        contains = [n for low, n in by_lower.items() if wanted in low]
        for group in (starts, contains):
            if group:
                return min(group, key=len)
        close = difflib.get_close_matches(wanted, list(by_lower), n=1, cutoff=0.6)
        return by_lower[close[0]] if close else None

    def open(self, name: str) -> str | None:
        app = self.find(name)
        if app is not None:
            self._launch(self._get_apps()[app])
        return app


def _calendar_event_url(title: str, start: object, end: object) -> str:
    """URL formulir acara Google Calendar yang sudah terisi (pengguna menekan Save sendiri)."""
    params = {"action": "TEMPLATE", "text": title}
    try:
        begin = datetime.fromisoformat(str(start))
        finish = datetime.fromisoformat(str(end)) if end else begin + timedelta(hours=1)
        params["dates"] = f"{begin:%Y%m%dT%H%M%S}/{finish:%Y%m%dT%H%M%S}"
    except ValueError:  # waktu tidak jelas: biarkan Fabio mengisinya di form
        pass
    params["ctz"] = "Asia/Jakarta"
    return "https://calendar.google.com/calendar/render?" + urlencode(params)


SETTINGS = {
    "wifi": "network-wifi", "bluetooth": "bluetooth", "suara": "sound", "layar": "display",
    "daya": "powersleep", "baterai": "batterysaver", "update": "windowsupdate", "aplikasi": "appsfeatures",
    "penyimpanan": "storagesense", "tema": "personalization", "notifikasi": "notifications",
    "mikrofon": "privacy-microphone", "umum": "",
}


CHEATSHEET = Path(__file__).resolve().parent.parent / "PERINTAH.md"
CAPABILITIES = (
    "Things Fabio can ask: open/close apps; close browser tabs (current, by title, or all matching); volume up/down/"
    "set/mute for the whole PC, Spotify, the browser (YouTube), Discord or any app; play Spotify or YouTube, a "
    "channel's live/newest video; pause/next/previous; Google search; Google Drive and Calendar, new events; find "
    "and open files/folders, Explorer or Windows search, Windows settings pages; scan the PC for junk, big files and "
    "duplicates and clean temp/browser cache/Recycle Bin; make lists (shopping, to-do) and add, cross off, read, "
    "open or delete them; type text, read/summarize/translate the clipboard, copy text; reminders/timers; PC "
    "status (RAM, CPU, disk); lock, screenshot, show desktop; write a prompt into Claude; game mode, sleep mode, "
    "normal mode; weather and a daily briefing; Pomodoro focus mode; look at the screen and explain errors; quick "
    "notes; shut down/restart/sleep timer; tidy the Downloads folder (with undo); work presets like 'mode kuliah'; "
    "WhatsApp message drafts. The full Indonesian cheat sheet is PERINTAH.md (daftar_perintah with buka=true opens it)."
)


def _open_in_notepad(path: str) -> None:
    subprocess.Popen(["notepad.exe", path])


def scan_roots() -> list[str]:
    import os

    return [f"{d}:\\" for d in "CDEFGHIJ" if os.path.isdir(f"{d}:\\")]


class ToolBox:
    data_tools = frozenset({
        "cari_file", "baca_clipboard", "info_sistem", "hasil_scan", "bersihkan_sampah", "baca_daftar",
        "semua_daftar", "daftar_perintah", "cuaca", "briefing", "lihat_layar", "baca_catatan", "rapikan_folder",
        "cari_spotify", "cari_youtube",
    })

    def __init__(
        self,
        launcher: AppLauncher,
        language: str = "English",
        press_key: Callable[[int], None] = _press_key,
        open_url: Callable[[str], None] = _open_url,
        spotify=None,
        set_clipboard: Callable[[str], None] = _set_clipboard,
        paste_into: Callable[[str], bool] = _paste_into,
        youtube=None,
        pc=None,
        files=None,
        remind: Callable[[float, str], None] | None = None,
        home: str | None = None,
        volume=None,
        windows=None,
        lists=None,
        notify: Callable[[str], None] | None = None,
        open_text: Callable[[str], None] = _open_in_notepad,
        scanner: Callable[..., object] | None = None,
        cleaner: Callable[..., tuple[int, int]] | None = None,
        background: Callable[[Callable[[], None]], None] | None = None,
        weather=None,
        notes=None,
        power=None,
        presets=None,
        contacts=None,
        vision: Callable[[str], str] | None = None,
        timer_factory=threading.Timer,
        now: Callable[[], datetime] = datetime.now,
    ) -> None:
        self._weather = weather
        self._notes = notes
        self._power = power
        self._presets = presets
        self._contacts = contacts
        self._vision = vision
        self._timer_factory = timer_factory
        self._now = now
        self._focus_timers: list = []
        self._focus_sessions = 0
        from jarvis import pc as pcmod

        self._home = home or str(Path.home())
        self._volume = volume
        self._windows = windows
        if lists is None:
            from jarvis.lists import ListStore, default_dir

            lists = ListStore(default_dir(self._home))
        self._lists = lists
        self._notify = notify
        self._open_text = open_text
        self._scanner = scanner
        self._cleaner = cleaner
        self._background = background or (lambda fn: threading.Thread(target=fn, name="scan-pc", daemon=True).start())
        self._scan_lock = threading.Lock()
        self._scanning = False
        self.last_scan = None
        self._language = language
        self._pc = pc if pc is not None else pcmod.PcActions()
        self._files = files if files is not None else pcmod.FileIndex(pcmod.default_roots(self._home))
        self._remind = remind
        if youtube is None:
            from jarvis.youtube import YouTube

            youtube = YouTube()
        self._youtube = youtube
        self._set_clipboard = set_clipboard
        self._paste_into = paste_into
        self._launcher = launcher
        self._spotify = spotify
        self._say = PHRASES.get(language, PHRASES["English"])
        self._press_key = press_key
        self._open_url = open_url

    @staticmethod
    def declarations() -> list[types.FunctionDeclaration]:
        text = {"type": "STRING"}
        return [
            types.FunctionDeclaration(
                name="buka_aplikasi",
                description="Open an app installed on Fabio's Windows PC, e.g. Discord, Steam, WhatsApp, Chrome.",
                parameters={"type": "OBJECT", "properties": {"nama": {**text, "description": "App name"}}, "required": ["nama"]},
            ),
            types.FunctionDeclaration(
                name="putar_spotify",
                description="Play a song, artist, album, or playlist on Spotify right away (best match is picked). "
                "Use when the title and artist are clear.",
                parameters={
                    "type": "OBJECT",
                    "properties": {
                        "kueri": {**text, "description": "Correctly spelled title, e.g. 'Rumah ke Rumah'"},
                        "artis": {**text, "description": "Artist name if known (optional)"},
                        "jenis": {"type": "STRING", "enum": ["track", "artist", "album", "playlist"]},
                    },
                    "required": ["kueri"],
                },
            ),
            types.FunctionDeclaration(
                name="cari_spotify",
                description="Search Spotify and get the top results with their uri, WITHOUT playing. Use when the "
                "title may be misheard or several songs could match; then play the right one with putar_spotify_uri.",
                parameters={
                    "type": "OBJECT",
                    "properties": {
                        "kueri": {**text, "description": "Search words"},
                        "jenis": {"type": "STRING", "enum": ["track", "artist", "album", "playlist"]},
                    },
                    "required": ["kueri"],
                },
            ),
            types.FunctionDeclaration(
                name="putar_spotify_uri",
                description="Play one exact Spotify result chosen from cari_spotify.",
                parameters={
                    "type": "OBJECT",
                    "properties": {
                        "uri": {**text, "description": "spotify:... uri from cari_spotify"},
                        "judul": {**text, "description": "Its title, to tell Fabio"},
                    },
                    "required": ["uri"],
                },
            ),
            types.FunctionDeclaration(
                name="cari_youtube",
                description="Search YouTube and get the top videos (title, channel, length, views, id) WITHOUT "
                "playing. Use when the video or song may be misheard or ambiguous; then play the right one with "
                "putar_video_youtube.",
                parameters={"type": "OBJECT", "properties": {"kueri": {**text, "description": "Search words"}}, "required": ["kueri"]},
            ),
            types.FunctionDeclaration(
                name="putar_video_youtube",
                description="Play one exact YouTube video chosen from cari_youtube.",
                parameters={
                    "type": "OBJECT",
                    "properties": {
                        "video_id": {**text, "description": "The id=... value from cari_youtube"},
                        "judul": {**text, "description": "Its title, to tell Fabio"},
                    },
                    "required": ["video_id"],
                },
            ),
            types.FunctionDeclaration(
                name="buka_youtube",
                description="Open YouTube in the browser, optionally showing search results. Use putar_youtube "
                "instead when he wants something played.",
                parameters={"type": "OBJECT", "properties": {"kueri": {**text, "description": "What to search for (optional)"}}},
            ),
            types.FunctionDeclaration(
                name="putar_youtube",
                description="Play a video or song on YouTube right away (opens the top result).",
                parameters={"type": "OBJECT", "properties": {"kueri": {**text, "description": "What to play"}}, "required": ["kueri"]},
            ),
            types.FunctionDeclaration(
                name="putar_channel_youtube",
                description="Play a YouTube channel's live stream if it is live now, otherwise its newest video. "
                "Use mode 'terbaru' when he explicitly wants the newest upload rather than the live stream.",
                parameters={
                    "type": "OBJECT",
                    "properties": {
                        "channel": {**text, "description": "Channel name, e.g. 'Windah Basudara'"},
                        "mode": {"type": "STRING", "enum": ["live_atau_terbaru", "terbaru"]},
                    },
                    "required": ["channel"],
                },
            ),
            types.FunctionDeclaration(
                name="buka_google_drive",
                description="Open Google Drive in the browser, searching for a file or folder name if given.",
                parameters={"type": "OBJECT", "properties": {"kueri": {**text, "description": "File or folder name (optional)"}}},
            ),
            types.FunctionDeclaration(
                name="buka_google_calendar",
                description="Open Google Calendar in the browser so Fabio can see his schedule.",
            ),
            types.FunctionDeclaration(
                name="buat_acara_kalender",
                description="Add an event to Google Calendar: opens a filled-in event form that Fabio saves himself. "
                "Convert relative times like 'besok jam 3 sore' to an exact local date-time.",
                parameters={
                    "type": "OBJECT",
                    "properties": {
                        "judul": {**text, "description": "Event title"},
                        "mulai": {**text, "description": "Start, local time, format YYYY-MM-DDTHH:MM"},
                        "selesai": {**text, "description": "End, same format (optional, default one hour later)"},
                    },
                    "required": ["judul"],
                },
            ),
            types.FunctionDeclaration(
                name="cari_google",
                description="Search the web: open a Google search in the browser for something Fabio wants to look up, "
                "especially current info like news, prices, weather, or schedules.",
                parameters={"type": "OBJECT", "properties": {"kueri": {**text, "description": "Search query"}}, "required": ["kueri"]},
            ),
            types.FunctionDeclaration(
                name="kontrol_media",
                description="Control whatever music or video is playing: pause/resume, next, previous. For volume "
                "use atur_volume instead.",
                parameters={
                    "type": "OBJECT",
                    "properties": {"aksi": {"type": "STRING", "enum": list(MEDIA_KEYS)}},
                    "required": ["aksi"],
                },
            ),
            types.FunctionDeclaration(
                name="tulis_prompt_claude",
                description="Open the Claude app (Claude / Claude Code) on this PC and type a prompt into it for Fabio. "
                "Write the full prompt yourself from his request: the goal, the context he mentioned (for example "
                "his deep learning course project), what he wants back, and any constraints. Write it in the "
                "language he used. It is pasted but not sent, so he can review it.",
                parameters={"type": "OBJECT", "properties": {"prompt": {**text, "description": "The complete prompt"}}, "required": ["prompt"]},
            ),
            types.FunctionDeclaration(
                name="cari_file",
                description="Find files or folders on Fabio's PC by name (all drives and his user folders). "
                "Returns the best matches so you can tell him or open one with buka_path. Set buka=true "
                "when he clearly wants it opened right away.",
                parameters={
                    "type": "OBJECT",
                    "properties": {
                        "nama": {**text, "description": "Words from the file or folder name"},
                        "jenis": {"type": "STRING", "enum": ["apa_saja", "file", "folder"]},
                        "buka": {"type": "BOOLEAN", "description": "Open the best match"},
                    },
                    "required": ["nama"],
                },
            ),
            types.FunctionDeclaration(
                name="buka_path",
                description="Open an exact file or folder path, e.g. one returned by cari_file.",
                parameters={"type": "OBJECT", "properties": {"path": {**text, "description": "Full path"}}, "required": ["path"]},
            ),
            types.FunctionDeclaration(
                name="buka_folder",
                description="Open a folder in File Explorer: Downloads, Documents, Desktop, Pictures, Videos, Music, "
                "This PC, a drive like 'drive D', or any folder by name.",
                parameters={"type": "OBJECT", "properties": {"nama": {**text, "description": "Folder name"}}, "required": ["nama"]},
            ),
            types.FunctionDeclaration(
                name="cari_di_explorer",
                description="Open a File Explorer search window showing results for some words, so Fabio can browse them.",
                parameters={"type": "OBJECT", "properties": {"kueri": {**text, "description": "Search words"}}, "required": ["kueri"]},
            ),
            types.FunctionDeclaration(
                name="cari_di_windows",
                description="Type a search into the Windows search bar (Start search) for apps, settings, or files.",
                parameters={"type": "OBJECT", "properties": {"kueri": {**text, "description": "Search words"}}, "required": ["kueri"]},
            ),
            types.FunctionDeclaration(
                name="buka_pengaturan",
                description="Open a Windows Settings page.",
                parameters={"type": "OBJECT", "properties": {"halaman": {"type": "STRING", "enum": list(SETTINGS)}}, "required": ["halaman"]},
            ),
            types.FunctionDeclaration(
                name="ketik_teks",
                description="Type text into whatever window or text box is active (dictation). Write exactly the "
                "text he wants typed, cleaned up, without your own comments.",
                parameters={"type": "OBJECT", "properties": {"teks": {**text, "description": "Text to type"}}, "required": ["teks"]},
            ),
            types.FunctionDeclaration(
                name="baca_clipboard",
                description="Read the text Fabio copied (clipboard) so you can summarize, translate, explain, or fix it.",
            ),
            types.FunctionDeclaration(
                name="salin_teks",
                description="Put text on the clipboard, e.g. a translation or a rewritten paragraph he asked for.",
                parameters={"type": "OBJECT", "properties": {"teks": {**text, "description": "Text to copy"}}, "required": ["teks"]},
            ),
            types.FunctionDeclaration(
                name="info_sistem",
                description="Get PC status: RAM, CPU load, free disk space per drive, battery, uptime.",
            ),
            types.FunctionDeclaration(name="kunci_layar", description="Lock the PC (Windows lock screen)."),
            types.FunctionDeclaration(name="tangkap_layar", description="Take a screenshot of the whole screen."),
            types.FunctionDeclaration(name="tampilkan_desktop", description="Minimize everything and show the desktop."),
            types.FunctionDeclaration(
                name="pengingat",
                description="Set a timer/reminder: after some minutes, say the reminder out loud.",
                parameters={
                    "type": "OBJECT",
                    "properties": {
                        "menit": {"type": "NUMBER", "description": "Minutes from now"},
                        "pesan": {**text, "description": "What to remind him about"},
                    },
                    "required": ["menit", "pesan"],
                },
            ),
            types.FunctionDeclaration(
                name="atur_volume",
                description="Change volume. target: 'sistem' for the whole PC (default), or an app: 'spotify', "
                "'browser' (also for YouTube in the browser), 'discord', or any app name. aksi: naik (louder), "
                "turun (quieter), atur (set to an exact percent), bisu (mute), suarakan (unmute). For naik/turun, "
                "persen is how much to change (default 10; use 20-30 for 'a lot', 5 for 'a little'); for atur it "
                "is the final level.",
                parameters={
                    "type": "OBJECT",
                    "properties": {
                        "target": {**text, "description": "sistem, spotify, browser, discord, or an app name"},
                        "aksi": {"type": "STRING", "enum": ["naik", "turun", "atur", "bisu", "suarakan"]},
                        "persen": {"type": "NUMBER", "description": "Percent (see description)"},
                    },
                    "required": ["aksi"],
                },
            ),
            types.FunctionDeclaration(
                name="tutup_tab",
                description="Close browser tabs. No judul: close the current tab (jumlah times). With judul: close "
                "the tab whose title contains it, e.g. 'YouTube' or 'Instagram'; semua=true closes every matching tab.",
                parameters={
                    "type": "OBJECT",
                    "properties": {
                        "judul": {**text, "description": "Words in the tab title (optional)"},
                        "jumlah": {"type": "NUMBER", "description": "How many current tabs to close (default 1)"},
                        "semua": {"type": "BOOLEAN", "description": "Close all tabs matching judul"},
                    },
                },
            ),
            types.FunctionDeclaration(
                name="tutup_aplikasi",
                description="Close an open app normally (like clicking X), e.g. Spotify, Discord, Brave, Word, Steam.",
                parameters={"type": "OBJECT", "properties": {"nama": {**text, "description": "App name"}}, "required": ["nama"]},
            ),
            types.FunctionDeclaration(
                name="scan_pc",
                description="Scan all drives for junk files (temp, browser cache, crash dumps, Recycle Bin, Windows "
                "update leftovers), files over 1 GB, duplicate files, old installers in download folders, and "
                "startup apps. Runs in the background (about two minutes), announces the result, and opens a report.",
            ),
            types.FunctionDeclaration(
                name="hasil_scan",
                description="Get the result of the latest PC scan so you can answer questions about it.",
            ),
            types.FunctionDeclaration(
                name="buka_laporan_scan",
                description="Open the latest PC scan report in Notepad.",
            ),
            types.FunctionDeclaration(
                name="bersihkan_sampah",
                description="Delete one safe junk category: temp (temp files older than a day and crash dumps), "
                "cache_browser (browser caches), recycle_bin (empty the Recycle Bin, permanent). First tell Fabio "
                "what will be removed and how big, ask him, and set sudah_dikonfirmasi=true only after he clearly "
                "says yes in this conversation.",
                parameters={
                    "type": "OBJECT",
                    "properties": {
                        "kategori": {"type": "STRING", "enum": ["temp", "cache_browser", "recycle_bin"]},
                        "sudah_dikonfirmasi": {"type": "BOOLEAN", "description": "He said yes to deleting it"},
                    },
                    "required": ["kategori"],
                },
            ),
            types.FunctionDeclaration(
                name="buat_daftar",
                description="Make a list (shopping list, to-do, assignments, packing list...) with its items. "
                "Saved as a text file and opened in Notepad. If the list exists, the items are added.",
                parameters={
                    "type": "OBJECT",
                    "properties": {
                        "nama": {**text, "description": "List name, e.g. 'Belanja', 'Tugas Kuliah'"},
                        "item": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "Items, one per entry"},
                    },
                    "required": ["nama"],
                },
            ),
            types.FunctionDeclaration(
                name="tambah_ke_daftar",
                description="Add items to an existing list.",
                parameters={
                    "type": "OBJECT",
                    "properties": {
                        "nama": {**text, "description": "List name"},
                        "item": {"type": "ARRAY", "items": {"type": "STRING"}},
                    },
                    "required": ["nama", "item"],
                },
            ),
            types.FunctionDeclaration(
                name="coret_dari_daftar",
                description="Cross items off a list as done, or remove them completely with hapus=true.",
                parameters={
                    "type": "OBJECT",
                    "properties": {
                        "nama": {**text, "description": "List name"},
                        "item": {"type": "ARRAY", "items": {"type": "STRING"}},
                        "hapus": {"type": "BOOLEAN", "description": "Remove instead of crossing off"},
                    },
                    "required": ["nama", "item"],
                },
            ),
            types.FunctionDeclaration(
                name="baca_daftar",
                description="Read a list's items so you can tell Fabio what is on it.",
                parameters={"type": "OBJECT", "properties": {"nama": {**text, "description": "List name"}}, "required": ["nama"]},
            ),
            types.FunctionDeclaration(name="semua_daftar", description="Get the names of all of Fabio's lists."),
            types.FunctionDeclaration(
                name="buka_daftar",
                description="Open a list in Notepad so Fabio can see or edit it.",
                parameters={"type": "OBJECT", "properties": {"nama": {**text, "description": "List name"}}, "required": ["nama"]},
            ),
            types.FunctionDeclaration(
                name="hapus_daftar",
                description="Delete a whole list (moved to the Recycle Bin). Only when he clearly asks.",
                parameters={"type": "OBJECT", "properties": {"nama": {**text, "description": "List name"}}, "required": ["nama"]},
            ),
            types.FunctionDeclaration(
                name="daftar_perintah",
                description="What you can do: returns your abilities so you can explain them briefly. buka=true also "
                "opens the full Indonesian command cheat sheet in Notepad.",
                parameters={"type": "OBJECT", "properties": {"buka": {"type": "BOOLEAN"}}},
            ),
            types.FunctionDeclaration(
                name="cuaca",
                description="Today's weather for a city (default: Fabio's home city).",
                parameters={"type": "OBJECT", "properties": {"kota": {**text, "description": "City (optional)"}}},
            ),
            types.FunctionDeclaration(
                name="briefing",
                description="Morning/daily briefing: date and time, today's weather in his home city, open items "
                "on his to-do lists, and anything scheduled. Summarize it in a few friendly sentences.",
            ),
            types.FunctionDeclaration(
                name="mode_fokus",
                description="Start a Pomodoro focus session: mutes Discord, optionally plays lo-fi on Spotify, "
                "announces the break when time is up, then the end of the break.",
                parameters={
                    "type": "OBJECT",
                    "properties": {
                        "menit": {"type": "NUMBER", "description": "Focus minutes (default 25)"},
                        "istirahat": {"type": "NUMBER", "description": "Break minutes (default 5)"},
                        "musik": {"type": "BOOLEAN", "description": "Play lo-fi music (default true)"},
                    },
                },
            ),
            types.FunctionDeclaration(name="stop_fokus", description="Stop the focus session early."),
            types.FunctionDeclaration(
                name="lihat_layar",
                description="Look at Fabio's screen (takes a screenshot) and answer his question about it: explain "
                "an error, a chart, a message, code, or what something on screen is.",
                parameters={"type": "OBJECT", "properties": {"pertanyaan": {**text, "description": "His question"}}},
            ),
            types.FunctionDeclaration(
                name="catat",
                description="Save a quick note (idea, thing to remember) with today's date.",
                parameters={"type": "OBJECT", "properties": {"teks": {**text, "description": "The note, cleaned up"}}, "required": ["teks"]},
            ),
            types.FunctionDeclaration(
                name="baca_catatan",
                description="Read his saved notes, filtered by time and/or keyword.",
                parameters={
                    "type": "OBJECT",
                    "properties": {
                        "waktu": {"type": "STRING", "enum": ["hari_ini", "kemarin", "minggu_ini", "semua"]},
                        "kata_kunci": {**text, "description": "Keyword (optional)"},
                    },
                },
            ),
            types.FunctionDeclaration(name="buka_catatan", description="Open the notes file in Notepad."),
            types.FunctionDeclaration(
                name="timer_daya",
                description="Shut down, restart, or sleep the PC after some minutes, or cancel a scheduled one. "
                "If he wants it right now, confirm first; the minimum delay is 30 seconds.",
                parameters={
                    "type": "OBJECT",
                    "properties": {
                        "aksi": {"type": "STRING", "enum": ["matikan", "restart", "tidur", "batal"]},
                        "menit": {"type": "NUMBER", "description": "Minutes from now"},
                    },
                    "required": ["aksi"],
                },
            ),
            types.FunctionDeclaration(
                name="rapikan_folder",
                description="Tidy a folder (default Downloads) by moving loose files into subfolders by type "
                "(Gambar, Video, Audio, Dokumen, Installer, Arsip, Kode, Lainnya). Nothing is deleted. First call "
                "without sudah_dikonfirmasi to get the plan, tell him, and call again with sudah_dikonfirmasi=true "
                "only after he agrees.",
                parameters={
                    "type": "OBJECT",
                    "properties": {
                        "folder": {**text, "description": "Folder name or path (default Downloads)"},
                        "sudah_dikonfirmasi": {"type": "BOOLEAN"},
                    },
                },
            ),
            types.FunctionDeclaration(name="batalkan_rapikan", description="Undo the last folder tidy."),
            types.FunctionDeclaration(
                name="jalankan_preset",
                description="Open a work preset: several apps, folders, sites and music at once, e.g. 'kuliah' "
                "(study) or 'santai' (chill). Presets are defined in Fabio's preset file.",
                parameters={"type": "OBJECT", "properties": {"nama": {**text, "description": "Preset name"}}, "required": ["nama"]},
            ),
            types.FunctionDeclaration(name="atur_preset", description="Open the preset file so Fabio can edit presets."),
            types.FunctionDeclaration(
                name="draf_whatsapp",
                description="Prepare a WhatsApp message to a contact: opens the chat with the text filled in. It is "
                "NOT sent; Fabio presses Enter himself. Write the message as he wants it.",
                parameters={
                    "type": "OBJECT",
                    "properties": {
                        "nama": {**text, "description": "Contact name"},
                        "pesan": {**text, "description": "Message text"},
                    },
                    "required": ["nama", "pesan"],
                },
            ),
            types.FunctionDeclaration(name="atur_kontak", description="Open the WhatsApp contacts file so Fabio can add numbers."),
            types.FunctionDeclaration(
                name="mode_game",
                description="Game mode: Fabio is about to play or is playing a game. You hide the orb and keep "
                "replies to a few words, but still answer 'Hey Emma'.",
            ),
            types.FunctionDeclaration(
                name="mode_normal",
                description="Back to normal/active mode (leave game mode).",
            ),
            types.FunctionDeclaration(
                name="mode_curhat",
                description="Turn curhat (heart-to-heart) mode on when Fabio wants to talk about his day or his "
                "feelings: you listen patiently, he gets more time to pause, and you remember more of the story. "
                "Turn it off when he is done or switches back to normal requests.",
                parameters={"type": "OBJECT", "properties": {"aktif": {"type": "BOOLEAN"}}, "required": ["aktif"]},
            ),
            types.FunctionDeclaration(
                name="abaikan",
                description="The audio was not meant for you (background noise, a video, other people talking). "
                "End quietly without saying anything.",
            ),
            types.FunctionDeclaration(
                name="mode_tidur",
                description="Go quiet (sleep mode) when Fabio asks you to mute, sleep, be quiet, or not interrupt him.",
            ),
            types.FunctionDeclaration(
                name="akhiri_sesi",
                description="End the conversation and go back to waiting for the wake word.",
            ),
        ]

    def execute(self, name: str, args: dict) -> str:
        """Jalankan satu fungsi dan kembalikan kalimat singkat untuk diucapkan."""
        args = args or {}
        if name == "buka_aplikasi":
            wanted = str(args.get("nama", ""))
            app = self._launcher.open(wanted)
            return self._say["opened"].format(app=app) if app else self._say["not_found"].format(name=wanted)
        if name == "putar_spotify":
            q = " ".join(str(args.get(k, "")).strip() for k in ("kueri", "artis") if args.get(k))
            if self._spotify is not None:
                try:
                    title = self._spotify.play(q, kind=str(args.get("jenis", "track")))
                    return self._say["spotify_playing"].format(title=title)
                except Exception:  # noqa: BLE001 - jatuh ke halaman pencarian
                    pass
            self._open_url("spotify:search:" + quote(q))
            return self._say["spotify"].format(q=q)
        if name == "cari_spotify":
            q = str(args.get("kueri", "")).strip()
            if self._spotify is None:
                return "Spotify is not connected; use putar_spotify instead."
            try:
                found = self._spotify.search(q, kind=str(args.get("jenis", "track")))
            except Exception as e:  # noqa: BLE001
                return f"Spotify search failed: {e}"
            if not found:
                return f"No Spotify results for {q}."
            return "Spotify results (best first):\n" + "\n".join(
                f"{i}. {label} (uri={uri})" for i, (label, uri) in enumerate(found, 1)
            )
        if name == "putar_spotify_uri":
            uri, title = str(args.get("uri", "")), str(args.get("judul", "")).strip()
            if self._spotify is None:
                return self._say["unknown"]
            try:
                self._spotify.play_uri(uri)
            except Exception:  # noqa: BLE001 - perangkat belum siap: buka lewat aplikasi Spotify
                if uri.startswith("spotify:"):
                    self._open_url(uri)
            return self._say["spotify_playing"].format(title=title or "it")
        if name == "cari_youtube":
            q = str(args.get("kueri", "")).strip()
            videos = self._youtube.search(q)
            if not videos:
                return f"No YouTube results for {q}."
            return "YouTube results (best first):\n" + "\n".join(f"{i}. {v.line()}" for i, v in enumerate(videos, 1))
        if name == "putar_video_youtube":
            vid = str(args.get("video_id", "")).strip()
            if not re.fullmatch(r"[\w-]{11}", vid):
                return self._say["unknown"]
            self._open_url(f"https://www.youtube.com/watch?v={vid}")
            return self._say["yt_play"].format(q=str(args.get("judul", "")).strip() or "the video")
        if name == "cari_google":
            q = str(args.get("kueri", ""))
            self._open_url("https://www.google.com/search?q=" + quote_plus(q))
            return self._say["google"].format(q=q)
        if name == "buka_youtube":
            q = str(args.get("kueri", "")).strip()
            if not q:
                self._open_url("https://www.youtube.com/")
                return self._say["media"]
            self._open_url("https://www.youtube.com/results?search_query=" + quote_plus(q))
            return self._say["youtube"].format(q=q)
        if name == "putar_youtube":
            q = str(args.get("kueri", "")).strip()
            self._open_url(self._youtube.video_for(q))
            return self._say["yt_play"].format(q=q)
        if name == "putar_channel_youtube":
            ch = str(args.get("channel", "")).strip()
            url, kind = self._youtube.channel_video(ch, prefer_live=args.get("mode") != "terbaru")
            self._open_url(url)
            return self._say["yt_" + kind].format(ch=ch)
        if name == "buka_google_drive":
            q = str(args.get("kueri", "")).strip()
            if not q:
                self._open_url("https://drive.google.com/drive/my-drive")
                return self._say["drive_home"]
            self._open_url("https://drive.google.com/drive/search?q=" + quote_plus(q))
            return self._say["drive"].format(q=q)
        if name == "buka_google_calendar":
            self._open_url("https://calendar.google.com/calendar/r")
            return self._say["calendar"]
        if name == "buat_acara_kalender":
            title = str(args.get("judul", "")).strip()
            self._open_url(_calendar_event_url(title, args.get("mulai"), args.get("selesai")))
            return self._say["event"].format(t=title)
        if name == "cari_file":
            q = str(args.get("nama", "")).strip()
            kind = {"file": "file", "folder": "folder"}.get(str(args.get("jenis", "")), "any")
            found = self._files.search(q, kind=kind)
            if not found:
                self._open_url(explorer_search_uri(q, default_roots(self._home)))
                return self._say["file_none"].format(q=q)
            if args.get("buka"):
                self._pc.open_path(found[0])
                return f"Opened {found[0]}. Other matches: " + "; ".join(found[1:]) if found[1:] else f"Opened {found[0]}."
            return "Matches (best first): " + "; ".join(found)
        if name == "buka_path":
            self._pc.open_path(str(args.get("path", "")))
            return self._say["path_opened"]
        if name == "buka_folder":
            wanted = str(args.get("nama", "")).strip()
            path = known_folder(wanted, self._home)
            if path is None:
                found = self._files.search(wanted, kind="folder", limit=1)
                if not found:
                    self._open_url(explorer_search_uri(wanted, default_roots(self._home)))
                    return self._say["file_none"].format(q=wanted)
                path = found[0]
            self._pc.open_path(path)
            return self._say["folder_opened"].format(name=wanted)
        if name == "cari_di_explorer":
            q = str(args.get("kueri", "")).strip()
            self._open_url(explorer_search_uri(q, default_roots(self._home)))
            return self._say["explorer_search"].format(q=q)
        if name == "cari_di_windows":
            q = str(args.get("kueri", "")).strip()
            self._pc.windows_search(q)
            return self._say["win_search"].format(q=q)
        if name == "buka_pengaturan":
            page = str(args.get("halaman", "umum"))
            self._open_url("ms-settings:" + SETTINGS.get(page, ""))
            return self._say["settings"].format(p=page)
        if name == "ketik_teks":
            self._pc.type_text(str(args.get("teks", "")))
            return self._say["typed"]
        if name == "baca_clipboard":
            clip = self._pc.read_clipboard().strip()
            return ("Clipboard text: " + clip[:4000]) if clip else self._say["clipboard_empty"]
        if name == "salin_teks":
            self._pc.set_clipboard(str(args.get("teks", "")))
            return self._say["copied"]
        if name == "info_sistem":
            return self._pc.system_info()
        if name == "kunci_layar":
            self._pc.lock()
            return self._say["locked"]
        if name == "tangkap_layar":
            self._pc.screenshot()
            return self._say["screenshot"]
        if name == "tampilkan_desktop":
            self._pc.show_desktop()
            return self._say["desktop"]
        if name == "pengingat":
            minutes = float(args.get("menit", 0) or 0)
            if self._remind is None or minutes <= 0:
                return self._say["unknown"]
            self._remind(minutes * 60, str(args.get("pesan", "")))
            return self._say["reminder"].format(m=f"{minutes:g}")
        if name == "tulis_prompt_claude":
            prompt = str(args.get("prompt", "")).strip()
            self._set_clipboard(prompt)
            if self._launcher.open("claude") and self._paste_into("Claude"):
                return self._say["claude"]
            return self._say["claude_clip"]
        if name == "kontrol_media":
            action = str(args.get("aksi", ""))
            if action not in MEDIA_KEYS:
                return self._say["unknown"]
            presses = VOLUME_STEPS if action.startswith("volume") else 1
            for _ in range(presses):
                self._press_key(MEDIA_KEYS[action])
            return self._say["media"]
        handler = getattr(self, "_do_" + name, None)
        if handler is not None:
            return handler(args)
        return self._say["unknown"]

    # ---------------------------------------------------------------- volume & jendela
    def _get_volume(self):
        if self._volume is None:
            from jarvis.winctl import VolumeControl

            self._volume = VolumeControl(spotify=self._spotify)
        return self._volume

    def _get_windows(self):
        if self._windows is None:
            from jarvis.winctl import WindowControl

            self._windows = WindowControl()
        return self._windows

    def _do_atur_volume(self, args: dict) -> str:
        target = str(args.get("target", "") or "sistem").strip()
        action = str(args.get("aksi", "naik"))
        pct = args.get("persen")
        pct = float(pct) if pct not in (None, "") else None
        label = "PC" if target.lower() in ("", "sistem", "system", "pc", "komputer") else target.title()
        status, level = self._get_volume().change(target, action, pct)
        if status == "ok":
            return self._say["vol"].format(t=label, v=level)
        if status in ("muted", "unmuted"):
            return self._say["vol_" + status].format(t=label)
        return self._say["vol_none"].format(t=label)

    def _do_tutup_tab(self, args: dict) -> str:
        n = int(float(args.get("jumlah") or 1))
        closed = self._get_windows().close_tab(str(args.get("judul", "") or ""), count=n, all_matching=bool(args.get("semua")))
        return self._say["tab_closed"].format(n=closed) if closed else self._say["tab_none"]

    def _do_tutup_aplikasi(self, args: dict) -> str:
        name = str(args.get("nama", "")).strip()
        closed = self._get_windows().close_app(name)
        if not closed:
            return self._say["app_none"].format(name=name)
        return self._say["app_closed"].format(apps=", ".join(p.removesuffix(".exe").title() for p in closed))

    # ---------------------------------------------------------------- scan & bersih-bersih
    def _do_scan_pc(self, args: dict) -> str:
        with self._scan_lock:
            if self._scanning:
                return self._say["scan_busy"]
            self._scanning = True
        self._background(self._run_scan)
        return self._say["scan_start"]

    def _run_scan(self) -> None:
        from jarvis import cleanup

        try:
            report = (self._scanner or cleanup.scan)(self._home, scan_roots())
            folder = cleanup.report_dir(self._home)
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"scan-{report.started:%Y%m%d-%H%M}.txt"
            path.write_text(report.markdown(), encoding="utf-8")
            self.last_scan = (report, str(path))
            safe = (report.junk_bytes(("temp", "cache_browser")) + report.recycle[0]) / 1024**3
            message = self._say["scan_done"].format(safe=f"{safe:.1f}", big=len(report.big_files), dup=len(report.duplicates))
            self._open_text(str(path))
        except Exception:  # noqa: BLE001 - scan tidak boleh menjatuhkan Emma
            message = self._say["scan_fail"]
        finally:
            with self._scan_lock:
                self._scanning = False
        if self._notify is not None:
            self._notify(message)

    def _do_hasil_scan(self, args: dict) -> str:
        if self._scanning:
            return "The scan is still running."
        if self.last_scan is None:
            return "No scan has been run yet. Offer to run scan_pc."
        report, path = self.last_scan
        top = "; ".join(f"{Path(p).name} {s / 1024**3:.1f} GB" for s, _, p in report.big_files[:5])
        return f"{report.summary()} Biggest files: {top or 'none'}. Report file: {path}"

    def _do_buka_laporan_scan(self, args: dict) -> str:
        if self.last_scan is None:
            from jarvis import cleanup

            reports = sorted(cleanup.report_dir(self._home).glob("scan-*.txt"))
            if not reports:
                return self._do_hasil_scan(args)
            path = str(reports[-1])
        else:
            path = self.last_scan[1]
        self._open_text(path)
        return self._say["path_opened"]

    def _do_bersihkan_sampah(self, args: dict) -> str:
        from jarvis import cleanup

        category = str(args.get("kategori", ""))
        if category not in cleanup.CLEANABLE:
            return "Unknown category. Only temp, cache_browser, or recycle_bin can be cleaned."
        if not args.get("sudah_dikonfirmasi"):
            return ("Not deleted yet. Tell Fabio what this category contains and its size (use hasil_scan if "
                    "needed), ask if he is sure, and call again with sudah_dikonfirmasi=true only if he says yes.")
        freed, count = (self._cleaner or cleanup.clean)(category, self._home)
        return f"Cleaned {category}: freed {freed / 1024**2:.0f} MB ({count} files). Files in use were skipped."

    # ---------------------------------------------------------------- daftar
    def _items(self, args: dict) -> list[str]:
        items = args.get("item") or []
        if isinstance(items, str):
            items = [items]
        return [str(i) for i in items if str(i).strip()]

    def _do_buat_daftar(self, args: dict) -> str:
        items = self._items(args)
        name, existed = self._lists.create(str(args.get("nama", "Daftar")), items)
        self._open_text(str(self._lists.path(name)))
        if existed:
            return self._say["list_added"].format(n=name)
        return self._say["list_new"].format(n=name, k=len(items))

    def _do_tambah_ke_daftar(self, args: dict) -> str:
        name = self._lists.add(str(args.get("nama", "")), self._items(args))
        return self._say["list_added"].format(n=name)

    def _do_coret_dari_daftar(self, args: dict) -> str:
        wanted = str(args.get("nama", ""))
        remove = bool(args.get("hapus"))
        name, hit = self._lists.check(wanted, self._items(args), remove=remove)
        if name is None:
            return self._say["list_none"].format(n=wanted)
        if not hit:
            return f"None of those items are on the {name} list."
        return self._say["list_removed" if remove else "list_checked"].format(items=", ".join(hit), n=name)

    def _do_baca_daftar(self, args: dict) -> str:
        from jarvis.lists import describe

        wanted = str(args.get("nama", ""))
        name, items = self._lists.read(wanted)
        if name is None:
            names = self._lists.names()
            return f"No list called {wanted}. Existing lists: {', '.join(names) or 'none'}."
        return describe(name, items)

    def _do_semua_daftar(self, args: dict) -> str:
        names = self._lists.names()
        return ("Fabio's lists: " + ", ".join(names)) if names else "Fabio has no lists yet."

    def _do_buka_daftar(self, args: dict) -> str:
        wanted = str(args.get("nama", ""))
        name = self._lists.find(wanted)
        if name is None:
            return self._say["list_none"].format(n=wanted)
        self._open_text(str(self._lists.path(name)))
        return self._say["list_opened"].format(n=name)

    def _do_hapus_daftar(self, args: dict) -> str:
        wanted = str(args.get("nama", ""))
        name = self._lists.delete(wanted)
        return self._say["list_deleted"].format(n=name) if name else self._say["list_none"].format(n=wanted)

    def _do_daftar_perintah(self, args: dict) -> str:
        if args.get("buka") and CHEATSHEET.exists():
            self._open_text(str(CHEATSHEET))
            return CAPABILITIES + " " + self._say["cheatsheet"]
        return CAPABILITIES

    # ---------------------------------------------------------------- cuaca & briefing
    def _get_weather(self):
        if self._weather is None:
            from jarvis.weather import Weather

            self._weather = Weather()
        return self._weather

    def _do_cuaca(self, args: dict) -> str:
        try:
            return self._get_weather().today(str(args.get("kota", "") or ""))
        except Exception:  # noqa: BLE001 - internet putus
            return "Weather is unavailable right now (no connection)."

    def _do_briefing(self, args: dict) -> str:
        from jarvis.lists import describe

        now = self._now()
        parts = [f"It is {now:%A %d %B %Y, %H:%M}.", self._do_cuaca({})]
        todo_lists = [n for n in self._lists.names() if any(k in n.lower() for k in ("to", "tugas", "kerja", "kuliah"))]
        for name in todo_lists or self._lists.names():
            real, items = self._lists.read(name)
            if real and any(not done for done, _ in items):
                parts.append(describe(real, items) + ".")
        if self._power is not None and self._power.pending:
            parts.append(f"A PC {self._power.pending} is scheduled.")
        if self._focus_timers:
            parts.append("A focus session is running.")
        return " ".join(parts)

    # ---------------------------------------------------------------- mode fokus
    def _timer(self, seconds: float, fn) -> None:
        t = self._timer_factory(seconds, fn)
        t.daemon = True
        t.start()
        self._focus_timers.append(t)

    def _cancel_focus(self) -> bool:
        had = bool(self._focus_timers)
        for t in self._focus_timers:
            t.cancel()
        self._focus_timers = []
        return had

    def _mute_discord(self, mute: bool) -> None:
        try:
            self._get_volume().change("discord", "bisu" if mute else "suarakan")
        except Exception:  # noqa: BLE001 - Discord tidak terbuka / audio tidak tersedia
            pass

    def _do_mode_fokus(self, args: dict) -> str:
        minutes = float(args.get("menit") or 25)
        brk = float(args.get("istirahat") or 5)
        self._cancel_focus()
        self._mute_discord(True)
        if args.get("musik", True) and self._spotify is not None:
            try:
                self._spotify.play("lofi study", kind="playlist")
            except Exception:  # noqa: BLE001
                pass
        self._focus_sessions += 1
        session = self._focus_sessions

        def on_break() -> None:
            self._mute_discord(False)
            self._say_later(self._say["focus_break"].format(n=session, b=f"{brk:g}"))
            self._focus_timers = []
            self._timer(brk * 60, on_end)

        def on_end() -> None:
            self._focus_timers = []
            self._say_later(self._say["focus_end"])

        self._timer(minutes * 60, on_break)
        return self._say["focus_start"].format(m=f"{minutes:g}")

    def _do_stop_fokus(self, args: dict) -> str:
        if not self._cancel_focus():
            return self._say["focus_none"]
        self._mute_discord(False)
        return self._say["focus_stop"]

    def _say_later(self, text: str) -> None:
        if self._notify is not None:
            self._notify(text)

    # ---------------------------------------------------------------- layar
    def _do_lihat_layar(self, args: dict) -> str:
        if self._vision is None:
            return "Screen reading is not available."
        try:
            return "What the screen shows: " + self._vision(str(args.get("pertanyaan", "") or ""))
        except Exception as e:  # noqa: BLE001
            return f"Couldn't read the screen ({type(e).__name__})."

    # ---------------------------------------------------------------- catatan
    def _get_notes(self):
        if self._notes is None:
            from jarvis.notes import Notes, default_path

            self._notes = Notes(default_path(self._home))
        return self._notes

    def _do_catat(self, args: dict) -> str:
        self._get_notes().add(str(args.get("teks", "")))
        return self._say["noted"]

    def _do_baca_catatan(self, args: dict) -> str:
        from jarvis.notes import describe

        return describe(self._get_notes().find(str(args.get("waktu") or "hari_ini"), str(args.get("kata_kunci", "") or "")))

    def _do_buka_catatan(self, args: dict) -> str:
        notes = self._get_notes()
        if not notes.path.exists():
            notes.path.parent.mkdir(parents=True, exist_ok=True)
            notes.path.write_text("", encoding="utf-8")
        self._open_text(str(notes.path))
        return self._say["notes_opened"]

    # ---------------------------------------------------------------- timer daya
    def _do_timer_daya(self, args: dict) -> str:
        if self._power is None:
            from jarvis.power import PowerTimer

            self._power = PowerTimer()
        action = str(args.get("aksi", ""))
        if action == "batal":
            return self._say["power_cancel" if self._power.cancel() else "power_none"]
        if action not in ("matikan", "restart", "tidur"):
            return self._say["unknown"]
        seconds = self._power.schedule(action, float(args.get("menit") or 0))
        verbs = {"English": {"matikan": "shut down", "restart": "restart", "tidur": "go to sleep"},
                 "Indonesian": {"matikan": "mati", "restart": "restart", "tidur": "tidur"}}
        verb = verbs.get(self._language, verbs["English"])[action]
        if seconds < 120:
            span = f"{seconds} seconds" if self._language != "Indonesian" else f"{seconds} detik"
        else:
            span = f"{seconds / 60:g} minutes" if self._language != "Indonesian" else f"{seconds / 60:g} menit"
        return self._say["power_set"].format(a=verb, m=span)

    # ---------------------------------------------------------------- rapikan folder
    def _tidy_target(self, name: str) -> str | None:
        name = name.strip() or "Downloads"
        if Path(name).is_dir():
            return name
        path = known_folder(name, self._home)
        if path and Path(path).is_dir():
            return path
        found = self._files.search(name, kind="folder", limit=1)
        return found[0] if found else None

    def _do_rapikan_folder(self, args: dict) -> str:
        from jarvis import organize

        wanted = str(args.get("folder", "") or "Downloads")
        folder = self._tidy_target(wanted)
        if folder is None:
            return f"No folder called {wanted} was found."
        moves = organize.plan(folder)
        if not args.get("sudah_dikonfirmasi") or not moves:
            return (f"Plan for {folder}: {organize.summarize(moves)} Nothing is deleted and it can be undone. "
                    "Tell Fabio the plan and ask if he wants it; call again with sudah_dikonfirmasi=true if yes.")
        from jarvis.cleanup import report_dir

        count, _log = organize.apply(moves, report_dir(self._home))
        return self._say["tidy_done"].format(n=count)

    def _do_batalkan_rapikan(self, args: dict) -> str:
        from jarvis import organize
        from jarvis.cleanup import report_dir

        count = organize.undo_last(report_dir(self._home))
        return self._say["tidy_undo"].format(n=count) if count else self._say["tidy_none"]

    # ---------------------------------------------------------------- preset & WhatsApp
    def _get_presets(self):
        if self._presets is None:
            from jarvis.presets import Presets, emma_dir

            self._presets = Presets(emma_dir(self._home) / "preset.json")
        return self._presets

    def _get_contacts(self):
        if self._contacts is None:
            from jarvis.presets import Contacts, emma_dir

            self._contacts = Contacts(emma_dir(self._home) / "kontak.json")
        return self._contacts

    def _do_jalankan_preset(self, args: dict) -> str:
        wanted = str(args.get("nama", ""))
        presets = self._get_presets()
        found = presets.find(wanted)
        if found is None:
            self._open_text(str(presets.path))
            return self._say["preset_none"].format(p=wanted, all=", ".join(presets.all()) or "none")
        name, steps = found
        opened: list[str] = []
        for step in steps:
            try:
                if "aplikasi" in step:
                    app = self._launcher.open(str(step["aplikasi"]))
                    if app:
                        opened.append(app)
                elif "url" in step:
                    self._open_url(str(step["url"]))
                    opened.append(str(step.get("label") or "a website"))
                elif "folder" in step:
                    target = self._tidy_target(str(step["folder"]))
                    if target:
                        self._pc.open_path(target)
                        opened.append(Path(target).name or target)
                elif "spotify" in step:
                    self.execute("putar_spotify", {"kueri": str(step["spotify"]), "jenis": "playlist"})
                    opened.append("Spotify")
                elif "youtube" in step:
                    self._open_url(self._youtube.video_for(str(step["youtube"])))
                    opened.append("YouTube")
            except Exception:  # noqa: BLE001 - satu langkah gagal tidak menghentikan yang lain
                continue
        return self._say["preset_done"].format(p=name.title(), items=", ".join(opened) or "nothing")

    def _do_atur_preset(self, args: dict) -> str:
        presets = self._get_presets()
        presets.all()  # buat file contoh bila belum ada
        self._open_text(str(presets.path))
        return self._say["path_opened"]

    def _do_draf_whatsapp(self, args: dict) -> str:
        from jarvis.presets import whatsapp_url

        name = str(args.get("nama", "")).strip()
        message = str(args.get("pesan", "")).strip()
        found = self._get_contacts().find(name)
        if found is not None:
            real, phone = found
            self._open_url(whatsapp_url(message, phone))
            return self._say["wa_ready"].format(n=real)
        self._set_clipboard(message)
        self._launcher.open("whatsapp")
        return self._say["wa_clip"].format(n=name)

    def _do_atur_kontak(self, args: dict) -> str:
        contacts = self._get_contacts()
        contacts.all()
        self._open_text(str(contacts.path))
        return self._say["contacts_opened"]
