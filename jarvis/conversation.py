"""Satu sesi percakapan: rekam ucapan → Gemini memahami audio → jawaban dibacakan Piper.

Versi gratis: memakai generate_content (free tier), bukan Live API.
"""

from __future__ import annotations

import asyncio
import json
import io
import re
import time
import traceback
import wave
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from google.genai import types

from jarvis.audio_io import beep
from jarvis.audio_utils import is_speech, normalize_pcm
from jarvis.config import Config
from jarvis.latency import LatencyLog
from jarvis.audio_io import MIC_LOST
from jarvis.recorder import CHUNK_S, MicLost, record_utterance
from jarvis.states import State, StateBus

MIC_RATE = 16000
PREFIX_BYTES = MIC_RATE * 2 * 3 // 2  # 1,5 detik terakhir sebelum wake word
MAX_EXCHANGES = 4  # 4 giliran tanya-jawab terakhir diingat
# Mode curhat: boleh jeda berpikir lebih lama tanpa dipotong, sesi tidak cepat selesai, cerita diingat lebih panjang.
CURHAT_END_SILENCE_S = 3.0
CURHAT_START_TIMEOUT_S = 30.0
CURHAT_MAX_EXCHANGES = 12

CURHAT_GUIDE = (
    "CURHAT MODE is on: Fabio wants to talk about his day or his feelings. Be a caring, patient friend who "
    "listens. First show you understood what he said and how he feels, in your own words; then ask at most "
    "one gentle question to help him go on, or simply invite him to continue. Do not rush to advice or "
    "solutions unless he asks for them, and do not lecture. You may use two to five sentences. Stay honest: "
    "be kind, but don't just agree with everything; if you see things differently, say so gently. Remember "
    "what he told you earlier in this conversation and refer back to it. Light humor is fine when the mood "
    "allows. If it fits naturally, you may encourage rest or talking with friends or family too, without "
    "pushing. If he mentions wanting to hurt himself, not wanting to live, or being in danger, take it "
    "seriously and respond with warmth; gently encourage him to reach someone he trusts or a professional "
    "right now, and tell him he can call Healing119 from the Ministry of Health by dialing 119 extension 8, "
    "or chat via healing119.id, any time. When he wants to stop talking about it or switches to a normal "
    "request, call mode_curhat with aktif false. "
)
MAX_TOOL_ROUNDS = 3  # hasil fungsi data boleh memicu paling banyak 2 panggilan lanjutan
POLL_S = 0.05
SLEEP_LISTEN_MAX_S = 6.0  # mode tidur: dengar paling lama 6 s setelah "Hey Emma"
SLEEP_START_TIMEOUT_S = 3.0
SLEEP_END_SILENCE_S = 1.0  # perintah bangun itu pendek; Vosk biasanya sudah yakin dalam 0,6-0,75 s
QUOTA_MSG = "Kuota Gemini habis atau koneksi gagal"
GENERIC_MSG = "Koneksi ke Gemini gagal"

END_SESSION = types.FunctionDeclaration(
    name="akhiri_sesi",
    description="End the conversation and go back to waiting for the wake word.",
)
PHRASES = {
    "English": {
        "bye": "Alright, catch you later!",
        "sorry": "Sorry, I didn't quite catch that.",
        "sleep": "Okay, going quiet. Say Hey {name}, wake up, when you need me.",
        "back": "I'm back! What do you need?",
        "game": "Game mode on. Have fun! I'll keep it short, just say Hey {name} if you need me.",
        "normal": "Normal mode, I'm all yours again.",
    },
    "Indonesian": {
        "bye": "Oke, sampai nanti ya!",
        "sorry": "Maaf, aku kurang nangkep tadi.",
        "sleep": "Oke, aku diam dulu. Bilang Hey {name}, bangun, kalau butuh aku.",
        "back": "Aku kembali! Ada yang bisa dibantu?",
        "game": "Mode game aktif. Selamat main! Aku jawab singkat aja, panggil Hey {name} kalau butuh.",
        "normal": "Mode normal, aku siap bantu lagi.",
    },
}
WAKE_UP = types.FunctionDeclaration(
    name="bangun",
    description="Wake up from sleep mode. Call ONLY if the speaker clearly asks you to wake up, come back, "
    "unmute, or activate (for example 'wake up', 'bangun', 'aktif lagi', 'mode normal', 'mode aktif', "
    "'udah boleh ngomong', 'I need you').",
)
SLEEP_INSTRUCTION = (
    "You are a voice assistant in sleep mode. You heard your wake word, possibly by accident (for example someone in a "
    "voice call). Call the function bangun only if the speaker clearly asks you to wake up, come back, unmute, "
    "or activate, or switches to normal or active mode. Otherwise do nothing and reply with an empty message."
)


COMMAND_EXAMPLES = (
    "How to map what he says to functions (he mixes Indonesian, English and slang; match the meaning, not exact "
    "words): "
    "Volume: 'kecilin/pelanin/turunin volume', 'suaranya kekencengan' -> atur_volume turun on sistem; 'gedein dikit' "
    "-> naik persen 5; 'volume 30 persen' -> atur 30; 'kecilin suara Spotify' -> target spotify; 'pelanin YouTube', "
    "'suara browser kegedean' -> target browser; 'mute Discord' -> bisu discord; 'unmute' -> suarakan. "
    "Tabs and apps: 'tutup tab ini', 'close this tab' -> tutup_tab; 'tutup dua tab' -> jumlah 2; 'tutup tab "
    "YouTube' -> judul YouTube; 'tutup semua tab Instagram' -> judul Instagram, semua true; 'tutup Spotify', "
    "'close Discord', 'matiin Steam' -> tutup_aplikasi. "
    "Cleanup: 'scan PC', 'cek file sampah', 'kenapa disk penuh', 'bersih-bersih laptop', 'cari file nggak "
    "berguna' -> scan_pc; 'hasil scan gimana', 'file besar apa aja' -> hasil_scan; 'buka laporannya' -> "
    "buka_laporan_scan; 'hapus file temp', 'bersihin cache', 'kosongin recycle bin' -> say the size and ask first, "
    "then bersihkan_sampah with sudah_dikonfirmasi only after he says yes. "
    "Lists: 'buatin list belanja telur, susu, roti' -> buat_daftar Belanja with three items; 'catat to-do: "
    "revisi bab 2' -> buat_daftar To-Do; 'tambahin kopi ke list belanja' -> tambah_ke_daftar; 'coret susu', 'susu "
    "udah dibeli' -> coret_dari_daftar; 'hapus roti dari list' -> coret_dari_daftar hapus true; 'isi list belanja "
    "apa aja' -> baca_daftar; 'aku punya list apa aja' -> semua_daftar; 'buka list tugas' -> buka_daftar. "
    "Modes: 'mode game', 'aku mau main game', 'lagi mabar' -> mode_game; 'mode normal', 'mode aktif', 'udah "
    "selesai main' -> mode_normal; 'mode tidur', 'jangan ganggu', 'aku lagi di Discord', 'diam dulu' -> "
    "mode_tidur. Help: 'kamu bisa apa aja', 'perintahnya apa aja' -> daftar_perintah; 'buka daftar perintah' -> "
    "daftar_perintah buka true. "
    "Daily help: 'briefing dong', 'good morning Emma, hari ini gimana' -> briefing; 'cuaca hari ini', 'bakal hujan "
    "nggak', 'cuaca di Bandung' -> cuaca; 'mulai fokus', 'pomodoro 50 menit', 'aku mau belajar' -> mode_fokus; "
    "'stop fokus', 'udahan belajarnya' -> stop_fokus; 'ini error apa', 'jelasin yang di layar', 'grafik ini "
    "maksudnya apa', 'cek kodingan aku' -> lihat_layar with his question; 'catat ...', 'ingetin ide ini ...', "
    "'simpan catatan ...' -> catat; 'catatan hari ini apa aja', 'aku nyatat apa soal CNN' -> baca_catatan; "
    "'matikan PC satu jam lagi', 'shutdown 30 menit lagi', 'restart PC', 'tidurin PC habis lagu ini' -> timer_daya; "
    "'batalin shutdown', 'nggak jadi matiin' -> timer_daya batal; 'rapihin folder download' -> rapikan_folder "
    "(plan first, then confirm); 'balikin lagi file downloadnya' -> batalkan_rapikan; 'mode kuliah', 'siapin buat "
    "ngerjain TA', 'mode santai' -> jalankan_preset; 'ubah preset' -> atur_preset; 'WA ke Budi aku telat 10 "
    "menit', 'chat Rina bilang makasih' -> draf_whatsapp (write the message naturally in Indonesian unless he "
    "says otherwise); 'tambah kontak' -> atur_kontak. "
    "If a request is unclear, ask one short question instead of guessing. "
)


def system_instruction(
    language: str, name: str = "Emma", now: datetime | None = None, game_mode: bool = False, curhat: bool = False
) -> str:
    now = now or datetime.now()
    game = (
        "GAME MODE is on: Fabio is gaming. Answer in a few words only, no small talk, no follow-up questions. "
        if game_mode and not curhat else ""
    )
    return game + (CURHAT_GUIDE if curhat else "") + (
        f"You are {name}, Fabio's personal voice assistant on his PC. Talk like a cheerful, relaxed friend: "
        "warm, casual, a little playful, using contractions and everyday words. Never stiff or formal, "
        "and don't call him 'sir'. "
        "Fabio is a data science student in Indonesia and may speak Indonesian or English. "
        f"Always reply in {language}. Keep replies short and conversational: one to three sentences "
        "unless he asks for more. Your reply is read aloud, so never use markdown, lists, or emoji. "
        "If his message sounds unfinished or he is hesitating (only filler like 'emm', 'apa ya', "
        "'wait', or a sentence that trails off), do not answer yet: reply only with a tiny nudge such as "
        "'Take your time, I'm listening.' or 'Mm-hmm, go on.' "
        "Use your functions whenever he asks: open apps, play music on Spotify, play YouTube videos or a "
        "channel's live stream or newest video, search Google, open Google Drive or Calendar, add calendar "
        "events, control media and volume, close tabs and apps, scan and clean the PC, manage lists, or "
        "write a prompt into Claude. "
        + COMMAND_EXAMPLES +
        "When he starts telling you about his day or his feelings, wants to vent, or says something like "
        "'aku mau curhat' or 'temenin ngobrol dong', call mode_curhat with aktif true and answer warmly. "
        f"If he says he is done (for example 'cukup', 'udah', 'makasih {name}', 'that's all'), "
        "call the function akhiri_sesi. "
        "If the audio is only background noise, music, a video, or people talking to each other and not to "
        "you, call the function abaikan and say nothing. "
        "Fabio often speaks Indonesian-accented English or mixes languages, so song, artist, video, and channel "
        "names may sound wrong or he may mispronounce them. Use your knowledge to turn what he said into the "
        "real, correctly spelled title and artist before searching (for example 'hati hati dijalam' is "
        "'Hati-Hati di Jalan' by Tulus). If you are sure, play directly with putar_spotify (fill artis when "
        "known) or putar_youtube. If unsure or several results could fit, call cari_spotify or cari_youtube, "
        "pick the result that best matches what he meant (prefer official versions, avoid covers, shorts, and "
        "long compilations unless he asked), then play it with putar_spotify_uri or putar_video_youtube. "
        "When a function returns information (files found, clipboard text, system status), answer him "
        "from it in your own short words; never read long paths aloud, just say the useful part. "
        f"Right now it is {now:%A} {now.day} {now:%B %Y, %H:%M} on Fabio's PC (Indonesian time). "
        "Use this for questions about the time or date and to turn words like 'besok' or 'jam 3 sore' "
        "into exact dates and times."
    )


def fixed_sentences(language: str, name: str) -> list[str]:
    """Kalimat-kalimat tetap Emma (per kalimat, seperti saat dibacakan) untuk disiapkan lebih dulu."""
    phrases = PHRASES.get(language, PHRASES["English"])
    return [s for text in phrases.values() for s in split_sentences(text.format(name=name))]


@dataclass
class SessionResult:
    reason: Literal["user_ended", "silence", "error", "mic_lost", "sleep", "ignored", "game", "normal"]
    error_message: str | None = None


MIN_SENTENCE_CHARS = 20


def split_sentences(text: str) -> list[str]:
    """Pecah jawaban per kalimat; kalimat yang sangat pendek digabung ke kalimat berikutnya."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text.strip()) if p.strip()]
    merged: list[str] = []
    carry = ""
    for part in parts:
        carry = f"{carry} {part}".strip()
        if len(carry) >= MIN_SENTENCE_CHARS:
            merged.append(carry)
            carry = ""
    if carry:
        if merged and len(carry) < MIN_SENTENCE_CHARS:
            merged[-1] = f"{merged[-1]} {carry}"
        else:
            merged.append(carry)
    return merged


def pcm_to_wav(pcm: bytes, rate: int = MIC_RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def _is_busy(e: Exception) -> bool:
    text = str(e).lower()
    return any(k in text for k in ("503", "unavailable", "overloaded", "high demand"))


def _is_quota_or_network(e: BaseException) -> bool:
    """Kuota habis (429/RESOURCE_EXHAUSTED/pesan 'quota') atau jaringan putus."""
    if isinstance(e, OSError):  # termasuk ConnectionError, socket.gaierror, TimeoutError
        return True
    text = str(e).lower()
    return any(k in text for k in ("resource_exhausted", "429", "quota"))


QUOTA_COOLDOWN_S = 60.0  # model yang kena batas per menit diistirahatkan selama ini


def _is_quota(e: BaseException) -> bool:
    text = str(e).lower()
    return "resource_exhausted" in text or "429" in text


BUSY_COOLDOWN_S = 30.0  # model yang sedang penuh (503) diistirahatkan sebentar


class ModelChain:
    """Pakai model tercepat; kalau kena batas kuota (429) atau server penuh (503), pindah ke model berikutnya.

    Free tier membatasi permintaan per menit per model (model cepat hanya 5/menit), jadi model
    yang kena 429 diistirahatkan QUOTA_COOLDOWN_S detik lalu dicoba lagi.
    """

    def __init__(self, models, call, clock=time.monotonic, cooldown_s: float = QUOTA_COOLDOWN_S):
        self.models = list(dict.fromkeys(m for m in models if m))
        self._call = call
        self._clock = clock
        self._cooldown_s = cooldown_s
        self._resting: dict[str, float] = {}

    async def __call__(self, contents, config):
        now = self._clock()
        ready = [m for m in self.models if self._resting.get(m, 0.0) <= now]
        last: BaseException | None = None
        for model in ready or self.models:
            try:
                return await self._call(model, contents, config)
            except Exception as e:  # noqa: BLE001
                if _is_quota(e):
                    self._resting[model] = self._clock() + self._cooldown_s
                elif _is_busy(e):  # server model ini sedang penuh (503): langsung coba model berikutnya
                    self._resting[model] = self._clock() + BUSY_COOLDOWN_S
                else:
                    raise
                last = e
        assert last is not None
        raise last



def make_generate(cfg: Config) -> ModelChain:
    """Satu klien Gemini untuk semua sesi (koneksi dipakai ulang) dengan cadangan model saat kuota habis."""
    from google import genai

    client = genai.Client(api_key=cfg.api_key)

    async def call(model, contents, config):
        return await client.aio.models.generate_content(model=model, contents=contents, config=config)

    return ModelChain([cfg.model, *cfg.fallback_models], call)


class Conversation:
    def __init__(
        self,
        cfg: Config,
        speaker,
        bus: StateBus,
        latency: LatencyLog,
        tts,
        generate: Callable[..., Awaitable] | None = None,
        mic_timeout_s: float = 2.0,
        toolbox=None,
        on_say: Callable[[str], None] | None = None,
        vad: Callable[[bytes], bool] | None = None,
        voice_check: Callable[[bytes], bool] | None = None,
        game_mode: bool = False,
        wake_listener=None,
        others_playing: Callable[[], bool] | None = None,
    ) -> None:
        self._wake_listener = wake_listener
        self._others_playing = others_playing
        self._vad = vad
        self._voice_check = voice_check
        self._on_say = on_say
        self._cfg = cfg
        self._speaker = speaker
        self._bus = bus
        self._latency = latency
        self._tts = tts
        self._generate = generate
        self._mic_timeout_s = mic_timeout_s
        self._toolbox = toolbox
        self._phrases = {
            k: v.format(name=cfg.assistant_name) for k, v in PHRASES.get(cfg.reply_language, PHRASES["English"]).items()
        }
        self.woke = False
        self._sleep_config = types.GenerateContentConfig(
            system_instruction=SLEEP_INSTRUCTION,
            tools=[types.Tool(function_declarations=[WAKE_UP])],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        self._declarations = toolbox.declarations() if toolbox is not None else [END_SESSION]
        self._game_mode = game_mode
        self._curhat = False
        self._config = self._make_config()

    def _make_config(self):
        return types.GenerateContentConfig(
            system_instruction=system_instruction(
                self._cfg.reply_language, self._cfg.assistant_name, game_mode=self._game_mode, curhat=self._curhat
            ),
            tools=[types.Tool(function_declarations=self._declarations)],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )

    def _set_curhat(self, on: bool) -> str:
        self._curhat = on
        self._config = self._make_config()
        return ("Curhat mode is on now. Answer him warmly following the CURHAT MODE guidance."
                if on else "Curhat mode is off. Back to normal short replies.")

    def _get_generate(self) -> Callable[..., Awaitable]:
        if self._generate is None:
            self._generate = make_generate(self._cfg)
        return self._generate

    async def run(self, prebuffer: bytes, mic_queue, asleep: bool = False) -> SessionResult:
        self._latency.mark("wake")
        try:
            prefix = prebuffer[-PREFIX_BYTES:]
            if asleep:
                if not await self._check_wake_request(prefix, mic_queue):
                    return SessionResult("silence")
                return await self._converse(b"", mic_queue, first=False)
            return await self._converse(prefix, mic_queue)
        except MicLost as e:
            return SessionResult("mic_lost", str(e))
        except Exception as e:  # noqa: BLE001 - sesi tidak boleh menjatuhkan program
            self._speaker.flush()
            self._bus.set(State.ERROR)
            self._log_error(e)
            beep()
            return SessionResult("error", QUOTA_MSG if _is_quota_or_network(e) else GENERIC_MSG)
        finally:
            self._latency.flush()

    async def _check_wake_request(self, prefix: bytes, mic_queue) -> bool:
        """Mode tidur: dengarkan diam-diam; bangun hanya bila diminta jelas.

        Jalur cepat: kalimat bangun ("wake up", "bangun", "mode normal") dikenali Vosk di PC begitu
        terucap. Bila tidak cocok, rekaman pendek dikirim ke Gemini sebagai cadangan.
        """
        listener = self._wake_listener
        if listener is not None:
            listener.reset()
            if listener.feed(prefix[-PREFIX_BYTES:]):
                return await self._wake()
        vad = self._vad or (lambda c: is_speech(c, self._cfg.speech_rms))
        audio = bytearray(prefix)
        waited = silent = 0.0
        spoke = False
        while waited < SLEEP_LISTEN_MAX_S:
            try:
                chunk = await asyncio.wait_for(mic_queue.get(), timeout=self._mic_timeout_s)
            except TimeoutError:
                raise MicLost("Mikrofon tidak mengirim suara") from None
            if chunk == MIC_LOST:
                raise MicLost("Mikrofon terputus")
            waited += CHUNK_S
            audio.extend(chunk)
            if listener is not None and listener.feed(chunk):
                return await self._wake()
            if vad(chunk):
                spoke, silent = True, 0.0
            else:
                silent += CHUNK_S
                if not spoke and waited >= SLEEP_START_TIMEOUT_S - 1e-9:
                    return False
                if spoke and silent >= SLEEP_END_SILENCE_S - 1e-9:
                    break
        if not spoke:
            return False
        user = types.Content(role="user", parts=[types.Part.from_bytes(data=pcm_to_wav(normalize_pcm(bytes(audio))), mime_type="audio/wav")])
        response = await self._get_generate()([user], self._sleep_config)
        if not any(c.name == "bangun" for c in (response.function_calls or [])):
            return False
        return await self._wake()

    async def _wake(self) -> bool:
        self.woke = True
        await self._say(self._phrases["back"])
        return True

    async def _converse(self, prefix: bytes, mic_queue, first: bool = True) -> SessionResult:
        exchanges: list[list[types.Content]] = []
        while True:
            self._bus.set(State.LISTENING)
            if not first:
                _discard_pending(mic_queue)  # buang suara Jarvis sendiri yang ikut terekam
            audio = await record_utterance(
                mic_queue,
                speech_rms=self._cfg.speech_rms,
                start_timeout_s=max(self._cfg.silence_timeout_s, CURHAT_START_TIMEOUT_S) if self._curhat
                else self._cfg.silence_timeout_s,
                end_silence_s=max(self._cfg.end_silence_s, CURHAT_END_SILENCE_S) if self._curhat
                else self._cfg.end_silence_s,
                prefix=prefix if first else b"",
                mic_timeout_s=self._mic_timeout_s,
                vad=self._vad,
            )
            if audio is None:
                return SessionResult("silence")
            self._latency.mark("speech_end")
            first = False

            self._bus.set(State.THINKING)
            user = types.Content(
                role="user",
                parts=[types.Part.from_bytes(data=pcm_to_wav(normalize_pcm(audio)), mime_type="audio/wav")],
            )
            keep = CURHAT_MAX_EXCHANGES if self._curhat else MAX_EXCHANGES
            history = [c for ex in exchanges[-keep:] for c in ex]
            exchange = [user]
            if await self._media_playing():
                # Ada video/musik yang bocor ke mic: cek sidik suara dulu supaya kuota Gemini tidak terbuang.
                if not await self._is_owner(audio):
                    return SessionResult("ignored")
                pending = asyncio.ensure_future(self._get_generate()(history + exchange, self._config))
                owner_check = None
            else:
                # Gemini dimulai bersamaan dengan cek sidik suara (~0,8 s): jawabannya dibuang kalau bukan suaramu.
                pending = asyncio.ensure_future(self._get_generate()(history + exchange, self._config))
                owner_check = audio
            try:
                owner = True if owner_check is None else await self._is_owner(owner_check)
            except BaseException:
                pending.cancel()
                raise
            if not owner:
                pending.cancel()
                return SessionResult("ignored")
            response = await pending
            self._latency.mark("reply_text")

            text = ""
            for _round in range(MAX_TOOL_ROUNDS):
                calls = response.function_calls or []
                names = {c.name for c in calls}
                if "abaikan" in names:
                    return SessionResult("ignored")
                if "akhiri_sesi" in names:
                    await self._say(self._phrases["bye"])
                    return SessionResult("user_ended")
                if "mode_tidur" in names:
                    await self._say(self._phrases["sleep"])
                    return SessionResult("sleep")
                for mode in ("game", "normal"):
                    if "mode_" + mode in names:
                        await self._say(self._phrases[mode])
                        return SessionResult(mode)
                model_text = (response.text or "").strip()
                if not calls or self._toolbox is None:
                    text = model_text or text or self._phrases["sorry"]
                    break
                results = []
                for c in calls:
                    if c.name == "mode_curhat":
                        results.append(self._set_curhat(bool((c.args or {}).get("aktif", True))))
                    else:
                        results.append(await asyncio.to_thread(self._toolbox.execute, c.name, c.args or {}))
                self._log_actions(calls, results)
                exchange.append(response.candidates[0].content)
                exchange.append(
                    types.Content(
                        role="user",
                        parts=[
                            types.Part.from_function_response(name=c.name, response={"result": r})
                            for c, r in zip(calls, results)
                        ],
                    )
                )
                text = model_text or " ".join(r for c, r in zip(calls, results) if c.name != "mode_curhat")
                if not names & (getattr(self._toolbox, "data_tools", frozenset()) | {"mode_curhat"}):
                    break
                self._bus.set(State.THINKING)
                response = await self._get_generate()(history + exchange, self._config)
            exchange.append(types.Content(role="model", parts=[types.Part.from_text(text=text)]))
            exchanges.append(exchange)
            await self._say(text)

    async def _media_playing(self) -> bool:
        if self._voice_check is None or self._others_playing is None:
            return False
        try:
            return await asyncio.to_thread(self._others_playing)
        except Exception:  # noqa: BLE001 - gagal membaca audio Windows: anggap tidak ada
            return False

    async def _is_owner(self, audio: bytes) -> bool:
        if self._voice_check is None:
            return True
        return await asyncio.to_thread(self._voice_check, audio)

    async def _say(self, text: str) -> None:
        """Bacakan per kalimat: kalimat berikutnya disusun sambil kalimat sebelumnya diputar."""
        if self._on_say is not None:
            self._on_say(text)
        for i, sentence in enumerate(split_sentences(text)):
            pcm, _rate = await asyncio.to_thread(self._tts.synthesize, sentence)
            if i == 0:
                self._bus.set(State.SPEAKING)
                self._latency.mark("first_audio")
            self._speaker.play(pcm)
        while self._speaker.is_playing():
            await asyncio.sleep(POLL_S)

    def _log_actions(self, calls, results) -> None:
        """Catat tiap aksi (fungsi, argumen, hasil) di logs/aksi.log untuk melacak salah dengar/salah pilih."""
        try:
            path = Path(self._cfg.log_dir) / "aksi.log"
            path.parent.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            with open(path, "a", encoding="utf-8") as f:
                for c, r in zip(calls, results):
                    args = json.dumps(dict(c.args or {}), ensure_ascii=False)
                    f.write(f"{stamp} {c.name} {args} -> {str(r)[:300]!r}\n")
        except OSError:
            pass

    def _log_error(self, e: Exception) -> None:
        try:
            path = Path(self._cfg.log_dir) / "errors.log"
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f:
                f.write(f"--- {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
                f.write("".join(traceback.format_exception(e)))
        except OSError:
            pass


def _discard_pending(mic_queue) -> None:
    while True:
        try:
            mic_queue.get_nowait()
        except asyncio.QueueEmpty:
            return
