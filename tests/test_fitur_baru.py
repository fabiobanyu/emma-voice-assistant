"""Tes fitur: volume, tutup tab/aplikasi, daftar, scan & bersih-bersih, mode game."""

import os
import time
from pathlib import Path

from jarvis import cleanup
from jarvis.lists import ListStore, describe
from jarvis.tools import AppLauncher, ToolBox
from jarvis.winctl import BROWSERS, VolumeControl, WindowControl, new_level, target_processes


# ------------------------------------------------------------------ volume
def test_target_processes_maps_common_names():
    assert target_processes("sistem") is None
    assert target_processes("") is None
    assert target_processes("YouTube") == BROWSERS
    assert target_processes("browser") == BROWSERS
    assert target_processes("Spotify") == {"spotify.exe"}
    assert target_processes("vlc media player") == {"vlc.exe"}
    assert target_processes("obs") == {"obs.exe"}


def test_new_level_steps_and_clamps():
    assert new_level(50, "naik", None) == 60
    assert new_level(50, "turun", 30) == 20
    assert new_level(95, "naik", 20) == 100
    assert new_level(5, "turun", None) == 0
    assert new_level(50, "atur", 30) == 30


class FakeAudio:
    def __init__(self, master=40, apps=None):
        self.master = master
        self.apps = dict(apps or {})
        self.muted = []

    def get_master(self):
        return self.master

    def set_master(self, level):
        self.master = level

    def set_master_mute(self, mute):
        self.muted.append(("master", mute))

    def get_app(self, names):
        levels = [v for k, v in self.apps.items() if k in names]
        return max(levels) if levels else None

    def set_app(self, names, level):
        hit = [k for k in self.apps if k in names]
        for k in hit:
            self.apps[k] = level
        return bool(hit)

    def set_app_mute(self, names, mute):
        hit = [k for k in self.apps if k in names]
        self.muted += [(k, mute) for k in hit]
        return bool(hit)


class FakeSpotifyVol:
    def __init__(self, level=70):
        self.level = level

    def get_volume(self):
        return self.level

    def set_volume(self, level):
        self.level = level


def test_volume_system_and_app():
    audio = FakeAudio(master=40, apps={"spotify.exe": 80, "brave.exe": 100})
    vc = VolumeControl(audio)
    assert vc.change("sistem", "naik") == ("ok", 50)
    assert vc.change("spotify", "atur", 30) == ("ok", 30)
    assert audio.apps["spotify.exe"] == 30
    assert vc.change("youtube", "turun", 25) == ("ok", 75)
    assert vc.change("discord", "bisu") == ("not_found", None)
    assert vc.change("browser", "bisu") == ("muted", None)
    assert vc.change("", "suarakan") == ("unmuted", None)


def test_spotify_volume_falls_back_to_web_api_when_playing_elsewhere():
    sp = FakeSpotifyVol(70)
    vc = VolumeControl(FakeAudio(), spotify=sp)
    assert vc.change("spotify", "turun", None) == ("ok", 60)
    assert sp.level == 60


# ------------------------------------------------------------------ tab & aplikasi
class FakeBrowser:
    """Satu jendela browser dengan beberapa tab; Ctrl+Tab pindah tab, Ctrl+W menutup tab aktif."""

    def __init__(self, tabs):
        self.tabs = list(tabs)
        self.active = 0
        self.keys = []

    def windows(self):
        return [(2, "Discord", "discord.exe"), (1, self.title(1), "brave.exe")] if self.tabs else []

    def title(self, hwnd):
        return f"{self.tabs[self.active]} - Brave" if self.tabs else ""

    def key(self, vk, *mods):
        self.keys.append(vk)
        if vk == 0x57:  # W
            self.tabs.pop(self.active)
            self.active = min(self.active, len(self.tabs) - 1)
        elif vk == 0x09:  # Tab
            self.active = (self.active + 1) % len(self.tabs)


def wc(browser, closed=None):
    return WindowControl(
        windows=browser.windows, focus=lambda h: None, key=browser.key, title_of=browser.title,
        post_close=(closed.append if closed is not None else lambda h: None), sleep=lambda s: None,
    )


def test_close_current_tab():
    b = FakeBrowser(["Gmail", "YouTube", "Docs"])
    assert wc(b).close_tab("") == 1
    assert b.tabs == ["YouTube", "Docs"]


def test_close_tab_by_title_cycles_to_it():
    b = FakeBrowser(["Gmail", "Docs", "Windah - YouTube", "Instagram"])
    assert wc(b).close_tab("youtube") == 1
    assert b.tabs == ["Gmail", "Docs", "Instagram"]


def test_close_all_matching_tabs():
    b = FakeBrowser(["A - YouTube", "Gmail", "B - YouTube", "Docs"])
    assert wc(b).close_tab("youtube", all_matching=True) == 2
    assert b.tabs == ["Gmail", "Docs"]


def test_close_tab_missing_title_closes_nothing():
    b = FakeBrowser(["Gmail", "Docs"])
    assert wc(b).close_tab("netflix") == 0
    assert b.tabs == ["Gmail", "Docs"]


def test_close_app_by_process_name_but_never_emma():
    closed = []
    windows = lambda: [(1, "Spotify Premium", "spotify.exe"), (2, "Emma", "pythonw.exe"),  # noqa: E731
                       (3, "Discord review - Brave", "brave.exe")]
    ctl = WindowControl(windows=windows, focus=lambda h: None, key=lambda *a: None, title_of=lambda h: "",
                        post_close=closed.append, sleep=lambda s: None)
    assert ctl.close_app("Spotify") == ["spotify.exe"]
    assert closed == [1]
    assert ctl.close_app("discord") == []  # judul tab browser tidak ikut ditutup
    assert ctl.close_app("python") == []


# ------------------------------------------------------------------ daftar
def test_list_create_add_check_read(tmp_path):
    store = ListStore(tmp_path)
    name, existed = store.create("list belanja", ["telur", "susu"])
    assert (name, existed) == ("Belanja", False)
    assert store.add("belanja", ["Kopi", "susu"]) == "Belanja"  # duplikat tidak ditambah
    real, hit = store.check("Belanj", ["susu"])
    assert (real, hit) == ("Belanja", ["susu"])
    _, items = store.read("belanja")
    assert items == [(False, "telur"), (True, "susu"), (False, "Kopi")]
    assert "telur; Kopi" in describe("Belanja", items)
    store.check("belanja", ["kopi"], remove=True)
    assert store.read("belanja")[1] == [(False, "telur"), (True, "susu")]


def test_list_delete_goes_to_trash(tmp_path):
    store = ListStore(tmp_path)
    store.create("To-Do", ["revisi bab 2"])
    trashed = []
    assert store.delete("to do", to_trash=trashed.append) == "To-Do"
    assert trashed == [str(tmp_path / "To-Do.txt")]


# ------------------------------------------------------------------ scan
def _file(path: Path, size: int, age_days: float = 0, fill: bytes = b"a") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(fill * size)
    t = time.time() - age_days * 86400
    os.utime(path, (t, t))


def test_scan_finds_big_files_duplicates_old_installers(tmp_path, monkeypatch):
    monkeypatch.setattr(cleanup, "BIG_FILE", 3000)
    monkeypatch.setattr(cleanup, "DUP_MIN", 1000)
    home = tmp_path / "home"
    drive = tmp_path / "D"
    _file(drive / "data" / "film.mkv", 5000)
    _file(drive / "a" / "data.csv", 1500, fill=b"x")
    _file(drive / "b" / "data copy.csv", 1500, fill=b"x")
    _file(drive / "c" / "lain.csv", 1500, fill=b"y")  # ukuran sama, isi beda
    _file(drive / "DOWNLOAD" / "setup.exe", 2000, age_days=90)
    _file(drive / "DOWNLOAD" / "baru.zip", 2000, age_days=1, fill=b"z")
    _file(drive / "steamapps" / "common" / "game.pak", 9000)  # data game tidak dilaporkan
    monkeypatch.setenv("TEMP", str(tmp_path / "temp"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    _file(tmp_path / "temp" / "lama.tmp", 700, age_days=3)
    _file(tmp_path / "temp" / "baru.tmp", 300)

    report = cleanup.scan(home, [str(drive)])
    assert [Path(p).name for _, _, p in report.big_files] == ["film.mkv"]
    assert len(report.duplicates) == 1 and sorted(Path(p).name for p in report.duplicates[0][1]) == ["data copy.csv", "data.csv"]
    assert [Path(p).name for _, _, p in report.old_installers] == ["setup.exe"]
    temp = [j for j in report.junk if j[1].startswith("File sementara")][0]
    assert temp[3] == 700  # hanya file temp yang lebih tua dari sehari
    text = report.markdown()
    assert "film.mkv" in text and "setup.exe" in text
    assert "scan finished" in report.summary().lower()


def test_clean_temp_only_removes_old_files(tmp_path, monkeypatch):
    monkeypatch.setenv("TEMP", str(tmp_path / "temp"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    _file(tmp_path / "temp" / "x" / "lama.tmp", 700, age_days=3)
    _file(tmp_path / "temp" / "baru.tmp", 300)
    freed, count = cleanup.clean("temp", tmp_path)
    assert (freed, count) == (700, 1)
    assert (tmp_path / "temp" / "baru.tmp").exists()
    assert not (tmp_path / "temp" / "x").exists()  # folder kosong ikut dibersihkan


# ------------------------------------------------------------------ ToolBox
def box(tmp_path, **kw):
    la = AppLauncher(list_apps=lambda: {}, launch=lambda a: None)
    opened = []
    b = ToolBox(la, open_url=lambda u: None, press_key=lambda k: None, home=str(tmp_path),
                lists=ListStore(tmp_path / "lists"), open_text=opened.append, **kw)
    return b, opened


def test_toolbox_volume_and_tabs(tmp_path):
    audio = FakeAudio(master=40, apps={"spotify.exe": 80})
    b, _ = box(tmp_path, volume=VolumeControl(audio), windows=wc(FakeBrowser(["Gmail", "YouTube"])))
    assert b.execute("atur_volume", {"aksi": "naik", "persen": 20}) == "PC volume is at 60 percent now."
    assert "Spotify volume is at 30" in b.execute("atur_volume", {"target": "spotify", "aksi": "atur", "persen": 30})
    assert "isn't playing" in b.execute("atur_volume", {"target": "discord", "aksi": "turun"})
    assert b.execute("tutup_tab", {"judul": "YouTube"}) == "Closed 1 tab(s)."
    assert b.execute("tutup_tab", {"judul": "Netflix"}) == "I couldn't find a browser tab like that."


def test_toolbox_lists_flow(tmp_path):
    b, opened = box(tmp_path)
    assert b.execute("buat_daftar", {"nama": "Belanja", "item": ["telur", "susu"]}) == "Made your Belanja list with 2 item(s)."
    assert opened == [str(tmp_path / "lists" / "Belanja.txt")]
    assert b.execute("tambah_ke_daftar", {"nama": "belanja", "item": "kopi"}) == "Added to your Belanja list."
    assert "susu" in b.execute("coret_dari_daftar", {"nama": "belanja", "item": ["susu"]})
    assert "open: telur; kopi" in b.execute("baca_daftar", {"nama": "belanja"})
    assert b.execute("semua_daftar", {}) == "Fabio's lists: Belanja"
    assert "don't have" in b.execute("buka_daftar", {"nama": "liburan"})


def test_toolbox_scan_runs_in_background_and_announces(tmp_path, monkeypatch):
    monkeypatch.setattr("jarvis.tools.scan_roots", lambda: [str(tmp_path)])
    jobs, said = [], []
    report = cleanup.ScanReport(started=__import__("datetime").datetime(2026, 12, 5, 6, 0))
    report.recycle = (2 * 1024**3, 3)
    b, opened = box(tmp_path, scanner=lambda home, roots: report, background=jobs.append, notify=said.append)
    assert "scanning" in b.execute("scan_pc", {}).lower()
    assert "still scanning" in b.execute("scan_pc", {}).lower()
    jobs[0]()
    assert said == ["Scan done! You can safely free about 2.0 gigabytes. I also found 0 big files and 0 sets of "
                    "duplicates. The full report is open in Notepad."]
    assert opened[0].endswith("scan-20261205-0600.txt")
    assert "Recycle Bin 2.0 GB" in b.execute("hasil_scan", {})


def test_toolbox_clean_needs_confirmation(tmp_path):
    cleaned = []
    b, _ = box(tmp_path, cleaner=lambda cat, home: cleaned.append(cat) or (5 * 1024**2, 9))
    assert "Not deleted yet" in b.execute("bersihkan_sampah", {"kategori": "temp"})
    assert cleaned == []
    assert "freed 5 MB (9 files)" in b.execute("bersihkan_sampah", {"kategori": "temp", "sudah_dikonfirmasi": True})
    assert "Unknown category" in b.execute("bersihkan_sampah", {"kategori": "system32", "sudah_dikonfirmasi": True})


def test_daftar_perintah_opens_cheatsheet(tmp_path):
    b, opened = box(tmp_path)
    assert "volume" in b.execute("daftar_perintah", {})
    assert opened == []
    b.execute("daftar_perintah", {"buka": True})
    assert opened and opened[0].endswith("PERINTAH.md")


def test_every_declared_tool_is_handled(tmp_path):
    handled_in_conversation = {"abaikan", "akhiri_sesi", "mode_tidur", "mode_game", "mode_normal"}
    b, _ = box(tmp_path)
    for d in ToolBox.declarations():
        if d.name in handled_in_conversation:
            continue
        has_branch = f'"{d.name}"' in Path("jarvis/tools.py").read_text(encoding="utf-8") or hasattr(b, "_do_" + d.name)
        assert has_branch, d.name


# ------------------------------------------------------------------ mode game
def test_game_mode_hides_orb_and_shortens_replies():
    from jarvis.conversation import system_instruction
    from jarvis.overlay.state import OverlayState, should_hide

    assert should_hide(False, "idle", "game")
    assert not should_hide(False, "idle", "normal")
    st = OverlayState()
    st.set_mode("game")
    assert st.snapshot()["mode"] == "game"
    assert system_instruction("English", game_mode=True).startswith("GAME MODE")
    assert "GAME MODE" not in system_instruction("English")
