from jarvis.tools import AppLauncher, ToolBox

APPS = {
    "Spotify": r"C:\Users\me\AppData\Roaming\Spotify\Spotify.exe",
    "Discord": "com.squirrel.Discord.Discord",
    "WhatsApp": "5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App",
    "Microsoft Edge": "MSEdge",
    "Steam": r"D:\APLICATION\steam\steam.exe",
    "Steam Support Center": "http://support.steampowered.com/",
}


def launcher():
    launched = []
    return AppLauncher(list_apps=lambda: dict(APPS), launch=launched.append), launched


def test_find_exact_case_insensitive():
    la, _ = launcher()
    assert la.find("spotify") == "Spotify"


def test_find_prefers_exact_over_longer_names():
    la, _ = launcher()
    assert la.find("steam") == "Steam"


def test_find_partial_and_typo():
    la, _ = launcher()
    assert la.find("edge") == "Microsoft Edge"
    assert la.find("discrod") == "Discord"


def test_find_unknown_returns_none():
    la, _ = launcher()
    assert la.find("photoshop") is None


def test_web_links_are_not_apps():
    la, _ = launcher()
    assert la.find("steam support center") is None


def test_open_launches_app_id():
    la, launched = launcher()
    assert la.open("whatsapp") == "WhatsApp"
    assert launched == ["5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App"]


def make_box(lang="English"):
    opened, keys, urls = [], [], []
    la = AppLauncher(list_apps=lambda: dict(APPS), launch=opened.append)
    box = ToolBox(la, language=lang, press_key=keys.append, open_url=urls.append)
    return box, opened, keys, urls


def test_toolbox_open_app_says_done():
    box, opened, _, _ = make_box()
    say = box.execute("buka_aplikasi", {"nama": "discord"})
    assert opened == ["com.squirrel.Discord.Discord"]
    assert "Discord" in say


def test_toolbox_open_unknown_app_says_not_found():
    box, opened, _, _ = make_box()
    say = box.execute("buka_aplikasi", {"nama": "photoshop"})
    assert opened == []
    assert "photoshop" in say.lower()


def test_toolbox_spotify_search_opens_uri():
    box, _, _, urls = make_box()
    box.execute("putar_spotify", {"kueri": "Hindia Rumah ke Rumah"})
    assert urls == ["spotify:search:Hindia%20Rumah%20ke%20Rumah"]


def test_toolbox_youtube_opens_search_url():
    box, _, _, urls = make_box()
    box.execute("buka_youtube", {"kueri": "tutorial pytorch"})
    assert urls == ["https://www.youtube.com/results?search_query=tutorial+pytorch"]


def test_toolbox_media_keys():
    box, _, keys, _ = make_box()
    box.execute("kontrol_media", {"aksi": "next"})
    box.execute("kontrol_media", {"aksi": "volume_up"})
    assert keys[0] == 0xB0
    assert keys[1:] == [0xAF] * 5


def test_toolbox_unknown_tool():
    box, *_ = make_box()
    assert box.execute("hapus_file", {}) != ""


def test_toolbox_indonesian_phrases():
    box, *_ = make_box(lang="Indonesian")
    assert "Discord" in box.execute("buka_aplikasi", {"nama": "discord"})
    assert "dibuka" in box.execute("buka_aplikasi", {"nama": "discord"})


def test_declarations_cover_all_tools():
    names = {d.name for d in ToolBox.declarations()}
    assert names == {"buka_aplikasi", "putar_spotify", "buka_youtube", "putar_youtube", "putar_channel_youtube",
                     "buka_google_drive", "buka_google_calendar", "buat_acara_kalender", "cari_google",
                     "kontrol_media", "tulis_prompt_claude", "mode_tidur", "akhiri_sesi",
                     "cari_file", "buka_path", "buka_folder", "cari_di_explorer", "cari_di_windows",
                     "buka_pengaturan", "ketik_teks", "baca_clipboard", "salin_teks", "info_sistem",
                     "kunci_layar", "tangkap_layar", "tampilkan_desktop", "pengingat", "abaikan",
                     "atur_volume", "tutup_tab", "tutup_aplikasi", "scan_pc", "hasil_scan", "buka_laporan_scan",
                     "bersihkan_sampah", "buat_daftar", "tambah_ke_daftar", "coret_dari_daftar", "baca_daftar",
                     "semua_daftar", "buka_daftar", "hapus_daftar", "daftar_perintah", "mode_game", "mode_normal",
                     "cuaca", "briefing", "mode_fokus", "stop_fokus", "lihat_layar", "catat", "baca_catatan",
                     "buka_catatan", "timer_daya", "rapikan_folder", "batalkan_rapikan", "jalankan_preset",
                     "atur_preset", "draf_whatsapp", "atur_kontak",
                     "cari_spotify", "putar_spotify_uri", "cari_youtube", "putar_video_youtube", "mode_curhat"}


class FakeSpotify:
    def __init__(self, fail=False):
        self.fail = fail
        self.calls = []

    def play(self, query, kind="track"):
        from jarvis.spotify import SpotifyError

        self.calls.append((query, kind))
        if self.fail:
            raise SpotifyError("no device")
        return "Rumah ke Rumah by Hindia"

    def search(self, query, kind="track", limit=5):
        self.calls.append(("search", query, kind))
        return [("Hati-Hati di Jalan by Tulus", "spotify:track:ok"), ("Diri by Tulus", "spotify:track:x")]

    def play_uri(self, uri):
        self.calls.append(("uri", uri))


def test_toolbox_spotify_plays_directly_when_connected():
    sp = FakeSpotify()
    opened, keys, urls = [], [], []
    la = AppLauncher(list_apps=lambda: dict(APPS), launch=opened.append)
    box = ToolBox(la, press_key=keys.append, open_url=urls.append, spotify=sp)
    say = box.execute("putar_spotify", {"kueri": "hindia", "jenis": "track"})
    assert sp.calls == [("hindia", "track")]
    assert "Rumah ke Rumah" in say
    assert urls == []


def test_toolbox_spotify_falls_back_to_search_on_error():
    sp = FakeSpotify(fail=True)
    urls = []
    la = AppLauncher(list_apps=lambda: dict(APPS), launch=lambda a: None)
    box = ToolBox(la, press_key=lambda k: None, open_url=urls.append, spotify=sp)
    box.execute("putar_spotify", {"kueri": "hindia"})
    assert urls == ["spotify:search:hindia"]


def test_toolbox_google_search_opens_browser():
    box, _, _, urls = make_box()
    say = box.execute("cari_google", {"kueri": "jadwal KRL hari ini"})
    assert urls == ["https://www.google.com/search?q=jadwal+KRL+hari+ini"]
    assert say


def claude_box(app_found=True):
    log = []
    apps = dict(APPS)
    if app_found:
        apps["Claude"] = "AnthropicPBC.Claude_fnn82j28hfe8t!Claude"
    la = AppLauncher(list_apps=lambda: apps, launch=lambda a: log.append(("open", a)))
    box = ToolBox(
        la, press_key=lambda k: None, open_url=lambda u: None,
        set_clipboard=lambda text: log.append(("clip", text)),
        paste_into=lambda title: log.append(("paste", title)) or True,
    )
    return box, log


def test_claude_prompt_copies_opens_and_pastes():
    box, log = claude_box()
    say = box.execute("tulis_prompt_claude", {"prompt": "Bantu saya menyusun arsitektur CNN untuk tugas besar."})
    assert log == [
        ("clip", "Bantu saya menyusun arsitektur CNN untuk tugas besar."),
        ("open", "AnthropicPBC.Claude_fnn82j28hfe8t!Claude"),
        ("paste", "Claude"),
    ]
    assert "Enter" in say


def test_claude_prompt_falls_back_to_clipboard_when_app_missing():
    box, log = claude_box(app_found=False)
    say = box.execute("tulis_prompt_claude", {"prompt": "x"})
    assert log == [("clip", "x")]
    assert "clipboard" in say.lower()


def test_sleep_tool_declared():
    names = {d.name for d in ToolBox.declarations()}
    assert {"tulis_prompt_claude", "mode_tidur"} <= names


class FakeYouTube:
    def __init__(self, kind="latest"):
        self.kind = kind
        self.calls = []

    def video_for(self, q):
        self.calls.append(("video", q))
        return "https://www.youtube.com/watch?v=TOPvid00001"

    def channel_video(self, name, prefer_live=True):
        self.calls.append(("channel", name, prefer_live))
        return "https://www.youtube.com/watch?v=CHANvid0001", self.kind


def yt_box(kind="latest", lang="English"):
    urls, yt = [], FakeYouTube(kind)
    box = ToolBox(AppLauncher(list_apps=dict, launch=lambda a: None), language=lang,
                  press_key=lambda k: None, open_url=urls.append, youtube=yt)
    return box, urls, yt


def test_putar_youtube_plays_top_video():
    box, urls, yt = yt_box()
    phrase = box.execute("putar_youtube", {"kueri": "lofi hip hop"})
    assert urls == ["https://www.youtube.com/watch?v=TOPvid00001"]
    assert "lofi hip hop" in phrase


def test_youtube_channel_live_says_live():
    box, urls, yt = yt_box(kind="live")
    phrase = box.execute("putar_channel_youtube", {"channel": "Windah Basudara"})
    assert urls == ["https://www.youtube.com/watch?v=CHANvid0001"]
    assert yt.calls == [("channel", "Windah Basudara", True)]
    assert "live" in phrase.lower() and "Windah Basudara" in phrase


def test_youtube_channel_latest_mode():
    box, urls, yt = yt_box(kind="latest")
    phrase = box.execute("putar_channel_youtube", {"channel": "Windah", "mode": "terbaru"})
    assert yt.calls == [("channel", "Windah", False)]
    assert "latest" in phrase.lower()


def test_buka_youtube_without_query_opens_home():
    box, urls, _ = yt_box()
    box.execute("buka_youtube", {})
    assert urls == ["https://www.youtube.com/"]


def test_google_drive_search_and_home():
    box, urls, _ = yt_box()
    box.execute("buka_google_drive", {"kueri": "Laporan Proyek"})
    box.execute("buka_google_drive", {})
    assert urls == ["https://drive.google.com/drive/search?q=Laporan+Proyek", "https://drive.google.com/drive/my-drive"]


def test_open_google_calendar():
    box, urls, _ = yt_box()
    box.execute("buka_google_calendar", {})
    assert urls == ["https://calendar.google.com/calendar/r"]


def test_create_calendar_event_opens_prefilled_form():
    box, urls, _ = yt_box()
    phrase = box.execute("buat_acara_kalender", {"judul": "Rapat Tim", "mulai": "2026-12-06T15:00"})
    assert urls == ["https://calendar.google.com/calendar/render?action=TEMPLATE&text=Rapat+Tim"
                    "&dates=20261206T150000%2F20261206T160000&ctz=Asia%2FJakarta"]
    assert "Save" in phrase


def test_create_calendar_event_with_end_and_bad_start():
    box, urls, _ = yt_box()
    box.execute("buat_acara_kalender", {"judul": "UAS", "mulai": "2026-12-10T08:00", "selesai": "2026-12-10T10:30"})
    box.execute("buat_acara_kalender", {"judul": "Sesuatu", "mulai": "besok"})
    assert "dates=20261210T080000%2F20261210T103000" in urls[0]
    assert urls[1] == "https://calendar.google.com/calendar/render?action=TEMPLATE&text=Sesuatu&ctz=Asia%2FJakarta"


def test_new_functions_are_declared():
    names = {d.name for d in ToolBox.declarations()}
    assert {"putar_youtube", "putar_channel_youtube", "buka_google_drive", "buka_google_calendar",
            "buat_acara_kalender"} <= names


class FakeFiles:
    def __init__(self, results):
        self.results = results
        self.queries = []

    def search(self, query, kind="any", limit=5):
        self.queries.append((query, kind))
        return self.results[:limit]


class FakePc:
    def __init__(self):
        self.done = []
        self.clipboard = "Teks yang disalin"

    def __getattr__(self, name):
        return lambda *a: self.done.append((name, *a))

    def read_clipboard(self):
        return self.clipboard

    def system_info(self):
        return "RAM 8.1/16 GB, disk D: 120 GB free"


def pc_box(results=(), lang="English"):
    urls, pc, files, reminders = [], FakePc(), FakeFiles(list(results)), []
    box = ToolBox(AppLauncher(list_apps=dict, launch=lambda a: None), language=lang, press_key=lambda k: None,
                  open_url=urls.append, youtube=FakeYouTube(), pc=pc, files=files,
                  remind=lambda s, m: reminders.append((s, m)), home="C:\\Users\\me")
    return box, urls, pc, files, reminders


def test_cari_file_lists_matches_for_gemini():
    box, _, pc, files, _ = pc_box(["D:\\Kuliah\\laporan.pdf", "D:\\Old\\laporan lama.pdf"])
    out = box.execute("cari_file", {"nama": "laporan", "jenis": "file"})
    assert files.queries == [("laporan", "file")]
    assert "D:\\Kuliah\\laporan.pdf" in out and "D:\\Old\\laporan lama.pdf" in out
    assert pc.done == []


def test_cari_file_with_buka_opens_best_match():
    box, _, pc, _, _ = pc_box(["D:\\Kuliah\\laporan.pdf"])
    out = box.execute("cari_file", {"nama": "laporan", "buka": True})
    assert pc.done == [("open_path", "D:\\Kuliah\\laporan.pdf")]
    assert "Opened" in out


def test_cari_file_nothing_found_opens_explorer_search():
    box, urls, _, _, _ = pc_box([])
    out = box.execute("cari_file", {"nama": "skripsi"})
    assert urls and urls[0].startswith("search-ms:query=skripsi")
    assert "No file" in out


def test_buka_folder_known_and_searched():
    box, _, pc, files, _ = pc_box(["D:\\Kuliah\\Capstone"])
    box.execute("buka_folder", {"nama": "downloads"})
    box.execute("buka_folder", {"nama": "capstone"})
    assert pc.done == [("open_path", "C:\\Users\\me\\Downloads"), ("open_path", "D:\\Kuliah\\Capstone")]
    assert files.queries == [("capstone", "folder")]


def test_buka_path_opens_given_path():
    box, _, pc, _, _ = pc_box()
    box.execute("buka_path", {"path": "D:\\Kuliah\\laporan.pdf"})
    assert pc.done == [("open_path", "D:\\Kuliah\\laporan.pdf")]


def test_cari_di_windows_and_explorer():
    box, urls, pc, _, _ = pc_box()
    box.execute("cari_di_windows", {"kueri": "bluetooth"})
    box.execute("cari_di_explorer", {"kueri": "foto wisuda"})
    assert pc.done == [("windows_search", "bluetooth")]
    assert urls[0].startswith("search-ms:query=foto%20wisuda")


def test_buka_pengaturan_maps_to_ms_settings():
    box, urls, _, _, _ = pc_box()
    box.execute("buka_pengaturan", {"halaman": "bluetooth"})
    box.execute("buka_pengaturan", {"halaman": "suara"})
    assert urls == ["ms-settings:bluetooth", "ms-settings:sound"]


def test_typing_clipboard_and_system_actions():
    box, _, pc, _, _ = pc_box()
    box.execute("ketik_teks", {"teks": "Halo semua"})
    box.execute("salin_teks", {"teks": "copy ini"})
    box.execute("kunci_layar", {})
    box.execute("tangkap_layar", {})
    box.execute("tampilkan_desktop", {})
    assert [d[0] for d in pc.done] == ["type_text", "set_clipboard", "lock", "screenshot", "show_desktop"]
    assert pc.done[0] == ("type_text", "Halo semua")


def test_data_tools_return_information():
    box, *_ = pc_box()
    assert "Teks yang disalin" in box.execute("baca_clipboard", {})
    assert "RAM" in box.execute("info_sistem", {})
    assert {"cari_file", "baca_clipboard", "info_sistem"} <= box.data_tools


def test_pengingat_schedules_reminder():
    box, _, _, _, reminders = pc_box()
    out = box.execute("pengingat", {"menit": 25, "pesan": "istirahat"})
    assert reminders == [(1500.0, "istirahat")]
    assert "25" in out


def sp_box():
    sp, urls = FakeSpotify(), []
    box = ToolBox(AppLauncher(list_apps=dict, launch=lambda a: None), press_key=lambda k: None,
                  open_url=urls.append, spotify=sp, youtube=FakeYouTubeSearch(), pc=FakePc(), files=FakeFiles([]))
    return box, sp, urls


class FakeYouTubeSearch(FakeYouTube):
    def search(self, q, limit=6):
        from jarvis.youtube import Video

        self.calls.append(("search", q))
        return [Video("OFFICIAL001", "TULUS - Hati-Hati di Jalan (Official)", "Tulus", "4:22", "67M views")]


def test_putar_spotify_with_artist_combines_query():
    box, sp, _ = sp_box()
    box.execute("putar_spotify", {"kueri": "hati hati di jalan", "artis": "Tulus"})
    assert sp.calls == [("hati hati di jalan Tulus", "track")]


def test_cari_spotify_lists_candidates_for_gemini():
    box, sp, _ = sp_box()
    out = box.execute("cari_spotify", {"kueri": "hati hati dijalam"})
    assert sp.calls == [("search", "hati hati dijalam", "track")]
    assert "1. Hati-Hati di Jalan by Tulus (uri=spotify:track:ok)" in out
    assert "cari_spotify" in box.data_tools


def test_putar_spotify_uri_plays_exact_choice():
    box, sp, _ = sp_box()
    out = box.execute("putar_spotify_uri", {"uri": "spotify:track:ok", "judul": "Hati-Hati di Jalan"})
    assert sp.calls == [("uri", "spotify:track:ok")]
    assert "Hati-Hati di Jalan" in out


def test_cari_youtube_lists_candidates_and_putar_video_plays_id():
    box, _, urls = sp_box()
    out = box.execute("cari_youtube", {"kueri": "tulus hati hati"})
    assert "1. TULUS - Hati-Hati di Jalan (Official) | Tulus | 4:22 | 67M views | id=OFFICIAL001" in out
    assert "cari_youtube" in box.data_tools
    box.execute("putar_video_youtube", {"video_id": "OFFICIAL001", "judul": "Hati-Hati di Jalan"})
    assert urls == ["https://www.youtube.com/watch?v=OFFICIAL001"]


def test_putar_video_youtube_rejects_bad_id():
    box, _, urls = sp_box()
    box.execute("putar_video_youtube", {"video_id": "../evil"})
    assert urls == []
