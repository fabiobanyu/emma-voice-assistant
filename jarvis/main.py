"""Titik masuk asisten (Emma): siaga menunggu "Hey Emma" atau Ctrl+Alt+K, lalu bercakap.

Jalankan:  python -m jarvis.main
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path

from jarvis.audio_io import MIC_LOST
from jarvis.audio_utils import AdaptiveVAD, RingBuffer
from jarvis.config import Config, ConfigError, load_config
from jarvis.conversation import SessionResult
from jarvis.states import State, StateBus

PREBUFFER_BYTES = 16000 * 2 * 2  # 2 detik audio sebelum wake word ikut dikirim

def status_text(state: State, name: str) -> str:
    return {
        State.IDLE: f"Siaga — ucapkan \"Hey {name}\" atau tekan Ctrl+Alt+K",
        State.LISTENING: "Mendengarkan...",
        State.THINKING: "Berpikir...",
        State.SPEAKING: "Berbicara...",
        State.ERROR: "Terjadi masalah",
        State.SLEEPING: f"Mode tidur - Ctrl+Alt+J, Ctrl+Alt+K, atau \"Hey {name}, wake up\" untuk membangunkan",
    }[state]


class Orchestrator:
    def __init__(
        self,
        cfg: Config,
        mic_queue: asyncio.Queue[bytes],
        detector,
        make_conversation: Callable[[], object],
        bus: StateBus,
        ring: RingBuffer,
        reopen_mic: Callable[[], Awaitable[None]] | None = None,
        mic_timeout_s: float = 2.0,
        audio_failed: Callable[[], bool] | None = None,
        stop_audio: Callable[[], None] | None = None,
        on_mode: Callable[[str], None] | None = None,
    ) -> None:
        self.asleep = False
        self.game = False
        self._on_mode = on_mode
        self._talk_now = False
        self._stop_audio = stop_audio
        self._session: asyncio.Task | None = None
        self._cfg = cfg
        self._queue = mic_queue
        self._detector = detector
        self._make_conversation = make_conversation
        self._bus = bus
        self._ring = ring
        self._reopen_mic = reopen_mic
        self._mic_timeout_s = mic_timeout_s
        self._audio_failed = audio_failed

    async def _mic_lost(self) -> None:
        print("Perangkat audio terputus, membuka ulang...")
        if self._reopen_mic is not None:
            await self._reopen_mic()

    async def step(self, chunk: bytes) -> None:
        if chunk == MIC_LOST:
            await self._mic_lost()
            return
        self._ring.push(chunk)
        forced, self._talk_now = self._talk_now, False
        if not forced and not self._detector.process(chunk):
            return

        prebuffer = self._ring.drain()
        conversation = self._make_conversation()
        self._session = asyncio.ensure_future(
            conversation.run(b"" if forced else prebuffer, self._queue, asleep=self.asleep)
        )
        try:
            result = await self._session
        except asyncio.CancelledError:
            if not self.asleep:  # dibatalkan karena program ditutup, bukan hotkey
                raise
            result = SessionResult("sleep")
        finally:
            self._session = None
        if result.reason == "sleep":
            self.asleep = True
        elif getattr(conversation, "woke", False):
            self.asleep = False
        if result.reason in ("game", "normal"):
            self.set_game(result.reason == "game")

        mic_lost = result.reason == "mic_lost"
        while not self._queue.empty():  # buang sisa suara, termasuk suara Jarvis sendiri
            if self._queue.get_nowait() == MIC_LOST:
                mic_lost = True
        self._detector.reset()
        if result.reason == "error" and result.error_message:
            print(result.error_message)
        self._bus.set(State.SLEEPING if self.asleep else State.IDLE)
        if mic_lost or (self._audio_failed is not None and self._audio_failed()):
            await self._mic_lost()

    def toggle_sleep(self) -> None:
        """Hotkey: tidurkan Jarvis (memotong percakapan yang sedang berjalan) atau bangunkan lagi."""
        self.asleep = not self.asleep
        if self.asleep and self._session is not None and not self._session.done():
            self._session.cancel()
            if self._stop_audio is not None:
                self._stop_audio()
        self._bus.set(State.SLEEPING if self.asleep else State.IDLE)

    def set_game(self, on: bool) -> None:
        """Mode game: orb disembunyikan, jawaban sangat singkat. Mode normal juga membangunkan dari tidur."""
        self.game = on
        if not on:
            self.asleep = False
        if self._on_mode is not None:
            self._on_mode("game" if on else "normal")
        print(f"[{self._cfg.assistant_name}] Mode {'game' if on else 'normal'}")

    def toggle_game(self) -> None:
        self.set_game(not self.game)

    def discard_pending(self) -> None:
        """Buang suara yang menumpuk (mis. sapaan Emma sendiri) supaya tidak memicu wake word."""
        while not self._queue.empty():
            self._queue.get_nowait()
        self._detector.reset()
        self._ring.drain()

    def talk_now(self) -> None:
        """Hotkey bicara: mulai mendengarkan di potongan mic berikutnya, tanpa wake word."""
        if self._session is not None and not self._session.done():
            return
        self.asleep = False
        self._talk_now = True

    async def run_forever(self) -> None:
        self._bus.set(State.IDLE)
        while True:
            try:
                chunk = await asyncio.wait_for(self._queue.get(), timeout=self._mic_timeout_s)
            except TimeoutError:
                chunk = MIC_LOST  # mic berhenti mengirim tanpa pemberitahuan
            await self.step(chunk)


def check_api_key(cfg: Config, get_model: Callable[[str], object] | None = None) -> None:
    """Cek gratis di awal: API key dan nama model valid. Jaringan putus hanya diperingatkan."""
    from google.genai import errors

    if get_model is None:
        from google import genai

        client = genai.Client(api_key=cfg.api_key)
        get_model = lambda name: client.models.get(model=name)  # noqa: E731
    try:
        get_model(cfg.model)
    except errors.ClientError as e:
        if e.code == 404:
            raise ConfigError(
                f"Model '{cfg.model}' tidak ditemukan. Ganti GEMINI_MODEL di file .env."
            ) from None
        raise ConfigError(
            "GEMINI_API_KEY ditolak Google (salah atau tidak aktif). Periksa file .env."
        ) from None
    except OSError:
        print("Peringatan: tidak bisa menghubungi Google (cek internet). Asisten tetap dijalankan.")


async def greet(speaker, voice, hour: int | None = None, name: str = "Emma") -> None:
    """Ucapkan sapaan sesuai jam saat asisten menyala."""
    from datetime import datetime

    from jarvis.greeting import greeting_for

    text = greeting_for(datetime.now().hour if hour is None else hour, name)
    print(f"[{name}] {text}")
    pcm, _ = await asyncio.to_thread(voice.synthesize, text)
    speaker.play(pcm)
    while speaker.is_playing():
        await asyncio.sleep(0.05)


async def _run(cfg: Config, overlay=None) -> int:
    from jarvis import audio_io, tts, wakeword
    from jarvis.conversation import Conversation, make_generate
    from jarvis.latency import LatencyLog
    from jarvis.tools import AppLauncher, ToolBox

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[bytes] = asyncio.Queue()
    bus = StateBus()
    name = cfg.assistant_name
    bus.subscribe(lambda s: print(f"[{name}] {status_text(s, name)}"))
    if overlay is not None:
        bus.subscribe(overlay.on_state)

    def make_mic():
        return audio_io.MicStream(queue, loop, on_chunk=overlay.on_mic_chunk if overlay is not None else None)

    try:
        print(f"Memuat pendengar \"Hey {name}\"...")
        try:
            detector = wakeword.NameWakeDetector(name)
        except Exception as e:  # vosk / model belum terpasang: pakai "Hey Jarvis" bawaan
            print(f"Pendengar nama gagal dimuat ({e}); memakai \"Hey Jarvis\".")
            detector = wakeword.WakeDetector(cfg.wake_threshold)
        print(f"Memuat suara {cfg.tts_voice}...")
        voice = tts.PhraseCache(tts.make_tts(cfg.tts_voice))
        speaker = audio_io.Speaker(samplerate=voice.sample_rate)
    except Exception as e:  # model gagal diunduh, tidak ada speaker, dll.
        print(f"Gagal memulai {name}: {e}")
        return 1
    latency = LatencyLog(cfg.log_dir)
    launcher = AppLauncher()
    spotify = None
    if cfg.spotify_client_id and Path(".spotify_cache").exists():
        from jarvis.spotify import SpotifyPlayer, make_client

        spotify = SpotifyPlayer(make_client(cfg.spotify_client_id), launch_app=lambda: launcher.open("spotify"))
    elif cfg.spotify_client_id:
        print("Spotify belum dihubungkan. Jalankan: python scripts/hubungkan_spotify.py")
    from jarvis.pc import FileIndex, default_roots

    files = FileIndex(default_roots(Path.home()))
    files.start_background()  # indeks nama file di disk, diperbarui tiap jam

    def remind(seconds: float, message: str) -> None:  # dipanggil dari thread alat
        async def announce() -> None:
            audio_io.beep()
            text = f"Hey, reminder: {message}"
            if overlay is not None:
                overlay.set_caption(text)
            pcm, _ = await asyncio.to_thread(voice.synthesize, text)
            speaker.play(pcm)

        loop.call_soon_threadsafe(loop.call_later, seconds, lambda: asyncio.ensure_future(announce()))

    def notify(text: str) -> None:  # dipanggil dari thread alat (mis. scan selesai): ucapkan segera
        async def announce() -> None:
            audio_io.beep()
            if overlay is not None:
                overlay.set_caption(text)
            print(f"[{name}] {text}")
            pcm, _ = await asyncio.to_thread(voice.synthesize, text)
            speaker.play(pcm)

        loop.call_soon_threadsafe(lambda: asyncio.ensure_future(announce()))

    from jarvis.vision import make_vision
    from jarvis.weather import Weather

    toolbox = ToolBox(
        launcher, language=cfg.reply_language, spotify=spotify, files=files, remind=remind, notify=notify,
        vision=make_vision(cfg.api_key, cfg.model), weather=Weather(home_city=cfg.home_city),
    )
    voice_check = None
    try:
        from jarvis.voiceprint import load_voiceprint

        vp = load_voiceprint()
    except Exception as e:  # vosk / model speaker belum terpasang
        print(f"Sidik suara tidak aktif ({e}).")
        vp = None
    if vp is None:
        print("Sidik suara belum direkam: Emma menanggapi suara siapa pun. Jalankan scripts/rekam_suara.py.")
    else:
        def voice_check(pcm: bytes) -> bool:
            ok = vp.matches(pcm)
            if not ok:
                print(f"[{name}] Bukan suaramu (jarak {vp.last_distance:.2f}), diabaikan.")
            return ok

        print(f"Sidik suara aktif: hanya menanggapi suaramu (ambang {vp.threshold:.2f}).")
    loop.run_in_executor(None, launcher.find, "")  # muat daftar aplikasi di latar belakang
    mic = await audio_io.open_mic_with_retry(make_mic, print, before_retry=audio_io.reinit_portaudio)

    async def reopen_audio() -> None:
        nonlocal mic, speaker
        mic.stop()
        speaker.close()
        audio_io.reinit_portaudio()  # muat ulang daftar perangkat (mic/headset dicolok ulang)
        while True:
            try:
                speaker = audio_io.Speaker(samplerate=voice.sample_rate)
                break
            except Exception:
                print("Speaker tidak ditemukan, mencoba lagi dalam 5 detik")
                await asyncio.sleep(5)
                audio_io.reinit_portaudio()
        mic = await audio_io.open_mic_with_retry(make_mic, print, before_retry=audio_io.reinit_portaudio)

    try:
        wake_listener = wakeword.WakePhraseListener(name)  # bangun cepat dari mode tidur, tanpa Gemini
    except Exception as e:  # vosk belum terpasang: tetap bisa bangun lewat Gemini
        print(f"Pendengar kalimat bangun tidak aktif ({e}).")
        wake_listener = None
    generate = make_generate(cfg)  # dipakai semua sesi: kuota per model diingat
    ducker = None
    try:
        import atexit
        from concurrent.futures import ThreadPoolExecutor

        from jarvis.ducking import Ducker

        ducker = Ducker()
        duck_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="duck")  # urutan kecil/kembali terjaga

        def on_state_duck(state: State) -> None:
            duck_worker.submit(ducker.duck if state == State.LISTENING else ducker.restore)

        bus.subscribe(on_state_duck)
        atexit.register(ducker.restore)
    except Exception as e:  # pycaw tidak tersedia
        print(f"Pengecil suara aplikasi lain tidak aktif ({e}).")
    vad = AdaptiveVAD(min_rms=cfg.speech_rms)  # satu untuk semua sesi: terus belajar tingkat hening kamar
    orch = Orchestrator(
        cfg,
        queue,
        detector,
        lambda: Conversation(
            cfg, speaker, bus, latency, voice, generate=generate, toolbox=toolbox,
            on_say=overlay.set_caption if overlay is not None else None, vad=vad, voice_check=voice_check,
            game_mode=orch.game, wake_listener=wake_listener,
            others_playing=ducker.others_playing if ducker is not None else None,
        ),
        bus,
        RingBuffer(PREBUFFER_BYTES),
        reopen_mic=reopen_audio,
        audio_failed=lambda: speaker.failed,
        stop_audio=lambda: speaker.flush(),
        on_mode=overlay.set_mode if overlay is not None else None,
    )
    from jarvis.hotkey import start_hotkey

    if start_hotkey(lambda: loop.call_soon_threadsafe(orch.toggle_sleep), key="J"):
        print(f"Hotkey Ctrl+Alt+J: tidurkan / bangunkan {name}")
    if start_hotkey(lambda: loop.call_soon_threadsafe(orch.talk_now), key="K"):
        print(f"Hotkey Ctrl+Alt+K: langsung bicara tanpa \"Hey {name}\"")
    if start_hotkey(lambda: loop.call_soon_threadsafe(orch.toggle_game), key="G"):
        print("Hotkey Ctrl+Alt+G: mode game nyala / mati")
    try:
        await greet(speaker, voice, name=name)
    except Exception as e:  # sapaan gagal tidak boleh menghentikan Jarvis
        print(f"Sapaan gagal: {e}")
    orch.discard_pending()
    from jarvis.conversation import fixed_sentences

    loop.run_in_executor(None, voice.warm, fixed_sentences(cfg.reply_language, name))  # "I'm back!" dsb. siap seketika
    print(f"[{name}] {status_text(State.IDLE, name)}")
    try:
        await orch.run_forever()
    finally:
        mic.stop()
        speaker.flush()
        speaker.close()
    return 0


def already_running(name: str = "Emma") -> bool:
    """True bila asisten lain sudah berjalan (mutex Windows bernama), supaya tidak ada dua Emma bersahutan."""
    import sys

    if sys.platform != "win32":
        return False
    import ctypes

    kernel32 = ctypes.windll.kernel32
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    handle = kernel32.CreateMutexW(None, False, f"Local\\JarvisAssistant-{name}")
    globals()["_INSTANCE_MUTEX"] = handle  # tetap dipegang selama program hidup
    return kernel32.GetLastError() == 183  # ERROR_ALREADY_EXISTS


def main() -> int:
    try:
        cfg = load_config()
        check_api_key(cfg)
    except ConfigError as e:
        print(f"Gagal memulai asisten: {e}")
        return 1
    if already_running(cfg.assistant_name):
        print(f"{cfg.assistant_name} sudah berjalan. Tutup yang lama dulu kalau mau menjalankan ulang.")
        return 0
    try:
        if cfg.overlay:
            try:
                import tkinter  # noqa: F401 - jendela orb

                from jarvis.overlay.state import OverlayState
                from jarvis.overlay.window import run_with_orb
            except ImportError as e:
                print(f"Orb tidak bisa ditampilkan ({e}); asisten jalan tanpa tampilan.")
            else:
                state = OverlayState()
                result: list[int] = []
                run_with_orb(state, lambda: result.append(asyncio.run(_run(cfg, overlay=state))))
                return result[0] if result else 0
        return asyncio.run(_run(cfg))
    except KeyboardInterrupt:
        print(f"\n{cfg.assistant_name} dimatikan.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
