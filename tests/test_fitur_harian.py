"""Tes fitur harian: cuaca/briefing, fokus, lihat layar, catatan, timer daya, rapikan folder, preset, WhatsApp."""

import json
import os
import time
from datetime import datetime
from pathlib import Path

from jarvis import organize
from jarvis.lists import ListStore
from jarvis.notes import Notes, describe
from jarvis.power import PowerTimer
from jarvis.presets import Contacts, Presets, normalize_phone, whatsapp_url
from jarvis.tools import AppLauncher, ToolBox
from jarvis.weather import Weather

NOW = datetime(2026, 12, 5, 7, 30)


GEOCODED = []


def fake_fetch(url):
    if "geocoding" in url:
        GEOCODED.append(url)
        if "Bandung" in url:
            return {"results": [{"name": "Kota Bandung", "latitude": -6.9, "longitude": 107.6}]}
        if "Jakarta" in url:
            return {"results": [{"name": "Jakarta", "latitude": -6.2, "longitude": 106.8}]}
        return {}
    return {"current": {"temperature_2m": 29.7, "weather_code": 2},
            "daily": {"temperature_2m_max": [31.0], "temperature_2m_min": [25.0],
                      "precipitation_probability_max": [70], "weather_code": [61]}}


def test_weather_today_home_and_other_city():
    w = Weather(fetch=fake_fetch, home_city="Jakarta")
    text = w.today()
    assert text.startswith("Weather in Jakarta: now 29.7°C, partly cloudy")
    assert w.today("rumah").startswith("Weather in Jakarta")
    assert "chance of rain 70% (suggest bringing an umbrella)" in text
    assert "Kota Bandung" in w.today("Bandung")
    assert w.today("Atlantis") == "I couldn't find a city called Atlantis."


def test_notes_add_and_find(tmp_path):
    clock = {"t": datetime(2026, 12, 4, 21, 0)}
    notes = Notes(tmp_path / "Catatan.txt", now=lambda: clock["t"])
    notes.add("ide: augmentasi rotasi untuk CNN")
    clock["t"] = NOW
    notes.add("beli kabel HDMI")
    assert [s for _, s in notes.find("hari_ini")] == ["beli kabel HDMI"]
    assert [s for _, s in notes.find("kemarin")] == ["ide: augmentasi rotasi untuk CNN"]
    assert len(notes.find("semua", "cnn")) == 1
    assert describe([]) == "No matching notes."


class FakeTimer:
    def __init__(self, seconds, fn):
        self.seconds, self.fn, self.cancelled, self.daemon = seconds, fn, False, False
        FakeTimer.made.append(self)

    def start(self):
        pass

    def cancel(self):
        self.cancelled = True


def test_power_timer_schedules_and_cancels():
    FakeTimer.made = []
    ran, slept = [], []
    p = PowerTimer(run=ran.append, sleep_now=lambda: slept.append(1), timer_factory=FakeTimer)
    assert p.schedule("matikan", 60) == 3600
    assert ["shutdown", "/s", "/t", "3600"] in ran
    assert p.schedule("restart", 0) == 30  # jeda minimum
    assert p.schedule("tidur", 10) == 600
    FakeTimer.made[-1].fn()
    assert slept == [1]
    p.schedule("tidur", 5)
    assert p.cancel() is True and FakeTimer.made[-1].cancelled
    assert ["shutdown", "/a"] in ran


def _touch(path: Path, age_s: float = 3600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x")
    t = time.time() - age_s
    os.utime(path, (t, t))


def test_organize_plan_apply_undo(tmp_path):
    dl = tmp_path / "Downloads"
    for name in ["foto.JPG", "laporan.pdf", "setup.exe", "data.zip", "aneh.xyz", "baru.pdf"]:
        _touch(dl / name, age_s=10 if name == "baru.pdf" else 3600)
    _touch(dl / "film.mp4.crdownload")
    _touch(dl / "Dokumen" / "laporan.pdf")  # bentrok nama
    (dl / "Proyek").mkdir()
    moves = organize.plan(dl)
    assert {s.name: d.parent.name for s, d in moves} == {
        "aneh.xyz": "Lainnya", "data.zip": "Arsip", "foto.JPG": "Gambar", "laporan.pdf": "Dokumen", "setup.exe": "Installer"}
    assert "5 file(s)" in organize.summarize(moves)
    count, log = organize.apply(moves, tmp_path / "logs")
    assert count == 5 and (dl / "Dokumen" / "laporan (1).pdf").exists() and (dl / "baru.pdf").exists()
    assert organize.undo_last(tmp_path / "logs") == 5
    assert (dl / "laporan.pdf").exists() and (dl / "setup.exe").exists() and not (dl / "Installer").exists()
    assert organize.undo_last(tmp_path / "logs") == 0


def test_presets_and_contacts_files(tmp_path):
    presets = Presets(tmp_path / "preset.json")
    assert presets.find("mode kuliah")[0] == "kuliah"  # file contoh dibuat otomatis
    assert presets.find("game") is None
    contacts = Contacts(tmp_path / "kontak.json")
    assert contacts.all() == {}  # contoh tidak dihitung
    (tmp_path / "kontak.json").write_text(json.dumps({"Budi Santoso": "0812-3456-789"}), encoding="utf-8")
    assert contacts.find("budi") == ("Budi Santoso", "628123456789")
    assert normalize_phone("+62 812 3") == "628123"
    assert whatsapp_url("aku telat 10 menit", "6281") == "whatsapp://send?phone=6281&text=aku%20telat%2010%20menit"


# ------------------------------------------------------------------ ToolBox
def box(tmp_path, **kw):
    apps = {"Claude": "claude", "WhatsApp": "wa", "Discord": "dc"}
    launched, urls, opened, clip = [], [], [], []
    la = AppLauncher(list_apps=lambda: dict(apps), launch=launched.append)
    b = ToolBox(la, open_url=urls.append, press_key=lambda k: None, home=str(tmp_path),
                lists=ListStore(tmp_path / "lists"), open_text=opened.append, set_clipboard=clip.append,
                now=lambda: NOW, **kw)
    return b, launched, urls, opened, clip


class FakeVolume:
    def __init__(self):
        self.calls = []

    def change(self, target, action, percent=None):
        self.calls.append((target, action))
        return "muted", None


def test_briefing_has_time_weather_and_todos(tmp_path):
    b, *_ = box(tmp_path, weather=Weather(fetch=fake_fetch, home_city="Jakarta"))
    b._lists.create("To-Do", ["revisi bab 2"])
    text = b.execute("briefing", {})
    assert text.startswith("It is Saturday 05 December 2026, 07:30.")
    assert "Jakarta" in text and "revisi bab 2" in text


def test_focus_mode_mutes_discord_and_announces_break(tmp_path):
    FakeTimer.made = []
    said, vol = [], FakeVolume()
    b, *_ = box(tmp_path, volume=vol, notify=said.append, timer_factory=FakeTimer)
    assert "25 minutes" in b.execute("mode_fokus", {"musik": False})
    assert vol.calls == [("discord", "bisu")] and FakeTimer.made[0].seconds == 1500
    FakeTimer.made[0].fn()  # waktu fokus habis
    assert vol.calls[-1] == ("discord", "suarakan")
    assert "focus session 1 is done" in said[0] and "5 minute break" in said[0]
    assert FakeTimer.made[1].seconds == 300
    FakeTimer.made[1].fn()
    assert "Break's over" in said[1]
    assert b.execute("stop_fokus", {}) == "There's no focus session running."


def test_stop_focus_cancels_timer(tmp_path):
    FakeTimer.made = []
    b, *_ = box(tmp_path, volume=FakeVolume(), timer_factory=FakeTimer)
    b.execute("mode_fokus", {"menit": 50, "musik": False})
    assert "stopped" in b.execute("stop_fokus", {})
    assert FakeTimer.made[0].cancelled


def test_look_at_screen_and_notes(tmp_path):
    b, *_, opened, _ = box(tmp_path, vision=lambda q: f"KeyError 'label' because of {q}")
    assert b.execute("lihat_layar", {"pertanyaan": "ini error apa"}) == "What the screen shows: KeyError 'label' because of ini error apa"
    assert b.execute("catat", {"teks": "pakai learning rate 1e-4"}) == "Noted!"
    assert "learning rate" in b.execute("baca_catatan", {})
    b.execute("buka_catatan", {})
    assert opened[-1].endswith("Catatan.txt")


def test_power_tool_speaks_delay(tmp_path):
    ran = []
    b, *_ = box(tmp_path, power=PowerTimer(run=ran.append, timer_factory=FakeTimer))
    assert b.execute("timer_daya", {"aksi": "matikan", "menit": 60}) == (
        "Okay, the PC will shut down in 60 minutes. Say Hey Emma, cancel, if you change your mind.")
    assert b.execute("timer_daya", {"aksi": "batal"}) == "Cancelled, the PC stays on."


def test_tidy_needs_confirmation_then_moves(tmp_path):
    _touch(tmp_path / "Downloads" / "foto.png")
    b, *_ = box(tmp_path)
    plan = b.execute("rapikan_folder", {})
    assert "1 file(s) would be moved" in plan and (tmp_path / "Downloads" / "foto.png").exists()
    assert b.execute("rapikan_folder", {"sudah_dikonfirmasi": True}).startswith("Done, I moved 1 files")
    assert (tmp_path / "Downloads" / "Gambar" / "foto.png").exists()
    assert b.execute("batalkan_rapikan", {}) == "Put 1 files back where they were."


def test_preset_opens_everything(tmp_path):
    b, launched, urls, opened, _ = box(tmp_path)
    pc_opened = []
    b._pc.open_path = pc_opened.append
    (tmp_path / "Documents").mkdir(exist_ok=True)
    text = b.execute("jalankan_preset", {"nama": "mode kuliah"})
    assert text.startswith("Kuliah mode is ready! I opened Claude, a website, Documents, Spotify")
    assert launched == ["claude"] and urls[0].startswith("https://drive.google.com")
    assert pc_opened == [str(tmp_path / "Documents")]
    assert "don't have a preset called gaming" in b.execute("jalankan_preset", {"nama": "gaming"})
    assert opened[-1].endswith("preset.json")


def test_whatsapp_draft_never_sends(tmp_path):
    b, launched, urls, _, clip = box(tmp_path)
    b._get_contacts().all()
    (tmp_path / "Documents" / "Emma" / "kontak.json").write_text(json.dumps({"Budi": "081234"}), encoding="utf-8")
    assert "ready in WhatsApp" in b.execute("draf_whatsapp", {"nama": "budi", "pesan": "aku telat 10 menit"})
    assert urls[-1] == "whatsapp://send?phone=6281234&text=aku%20telat%2010%20menit"
    assert "clipboard" in b.execute("draf_whatsapp", {"nama": "Rina", "pesan": "makasih ya"})
    assert clip == ["makasih ya"] and launched == ["wa"]


def test_make_vision_sends_screenshot_and_question():
    from jarvis.vision import make_vision

    class FakeModels:
        def generate_content(self, model, contents):
            self.seen = (model, contents)
            return type("R", (), {"text": " It's a KeyError. "})()

    class FakeClient:
        models = FakeModels()

    ask = make_vision("k", "gemini-x", grab=lambda: b"jpeg", client=FakeClient())
    assert ask("ini error apa") == "It's a KeyError."
    model, contents = FakeClient.models.seen
    assert model == "gemini-x" and "ini error apa" in contents[1]


def test_home_city_is_geocoded_once():
    GEOCODED.clear()
    w = Weather(fetch=fake_fetch, home_city="Jakarta")
    w.today()
    w.today("sini")
    assert len(GEOCODED) == 1


def test_weather_module_has_no_hardcoded_home():
    import jarvis.weather as weather

    assert not hasattr(weather, "HOME_CITY")
