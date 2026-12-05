import numpy as np

from jarvis.config import Config
from jarvis.conversation import Conversation, SessionResult
from jarvis.latency import LatencyLog
from jarvis.states import State, StateBus
from jarvis.audio_io import MIC_LOST
from tests.fakes import FakeClock, FakeGenerate, FakeSpeaker, FakeToolBox, FakeTTS, ScriptedMicQueue, reply

LOUD = (np.ones(1280, dtype=np.int16) * 3000).tobytes()
QUIET = np.zeros(1280, dtype=np.int16).tobytes()
UTTER = [LOUD, LOUD] + [QUIET] * 10  # ucapan + 0.8 s hening
NO_SPEECH = [QUIET] * 7  # > 0.48 s tanpa ucapan


def cfg(tmp_path, lang="English"):
    return Config(
        "k", "gemini-3.5-flash-lite", 0.5, 0.48, tmp_path, 500.0, "af_heart", lang, end_silence_s=0.8
    )


def make(tmp_path, gen, lang="English", toolbox=None):
    bus, history = StateBus(), []
    bus.subscribe(history.append)
    spk, tts = FakeSpeaker(), FakeTTS()
    conv = Conversation(
        cfg(tmp_path, lang), spk, bus, LatencyLog(tmp_path, clock=FakeClock()), tts, generate=gen, toolbox=toolbox
    )
    return conv, history, spk, tts


async def test_one_exchange_then_silence(tmp_path):
    gen = FakeGenerate([reply("Hello, sir.")])
    conv, history, spk, tts = make(tmp_path, gen)
    result = await conv.run(b"", ScriptedMicQueue(UTTER + NO_SPEECH))
    assert result.reason == "silence"
    assert tts.spoken == ["Hello, sir."]
    assert spk.played == [b"Hello, sir."]
    assert history[:4] == [State.LISTENING, State.THINKING, State.SPEAKING, State.LISTENING]


async def test_audio_sent_as_wav_with_prebuffer(tmp_path):
    gen = FakeGenerate([reply("Hi.")])
    conv, *_ = make(tmp_path, gen)
    prefix = LOUD
    await conv.run(prefix, ScriptedMicQueue([QUIET] * 10 + NO_SPEECH))
    part = gen.calls[0][0][-1].parts[0]
    assert part.inline_data.mime_type == "audio/wav"
    assert part.inline_data.data[:4] == b"RIFF"
    samples = np.frombuffer(part.inline_data.data[44:], dtype=np.int16)
    assert (samples[:1280] == 20000).all()  # prefix ikut terkirim, sudah dikuatkan


async def test_no_speech_after_wake_ends_without_calling_gemini(tmp_path):
    gen = FakeGenerate([])
    conv, *_ = make(tmp_path, gen)
    result = await conv.run(b"", ScriptedMicQueue(NO_SPEECH))
    assert result.reason == "silence"
    assert gen.calls == []


async def test_akhiri_sesi_ends_session_with_goodbye(tmp_path):
    gen = FakeGenerate([reply(calls=["akhiri_sesi"])])
    conv, _, spk, tts = make(tmp_path, gen)
    result = await conv.run(b"", ScriptedMicQueue(UTTER))
    assert result == SessionResult("user_ended")
    assert tts.spoken == ["Alright, catch you later!"]


async def test_goodbye_in_indonesian_when_reply_language_indonesian(tmp_path):
    gen = FakeGenerate([reply(calls=["akhiri_sesi"])])
    conv, _, _, tts = make(tmp_path, gen, lang="Indonesian")
    await conv.run(b"", ScriptedMicQueue(UTTER))
    assert tts.spoken == ["Oke, sampai nanti ya!"]


async def test_history_grows_across_turns(tmp_path):
    gen = FakeGenerate([reply("One."), reply("Two.")])
    conv, *_ = make(tmp_path, gen)
    await conv.run(b"", ScriptedMicQueue(UTTER + UTTER + NO_SPEECH))
    roles = [c.role for c in gen.calls[1][0]]
    assert roles == ["user", "model", "user"]


async def test_history_is_capped(tmp_path):
    gen = FakeGenerate([reply(f"R{i}.") for i in range(8)])
    conv, *_ = make(tmp_path, gen)
    await conv.run(b"", ScriptedMicQueue(UTTER * 8 + NO_SPEECH))
    last = gen.calls[-1][0]
    assert len(last) <= 9
    assert last[0].role == "user"


async def test_empty_reply_says_sorry(tmp_path):
    gen = FakeGenerate([reply(None)])
    conv, _, _, tts = make(tmp_path, gen)
    await conv.run(b"", ScriptedMicQueue(UTTER + NO_SPEECH))
    assert tts.spoken == ["Sorry, I didn't quite catch that."]


async def test_system_instruction_names_reply_language(tmp_path):
    gen = FakeGenerate([reply("Hi.")])
    conv, *_ = make(tmp_path, gen, lang="English")
    await conv.run(b"", ScriptedMicQueue(UTTER + NO_SPEECH))
    config = gen.calls[0][1]
    assert "English" in config.system_instruction
    assert config.tools[0].function_declarations[0].name == "akhiri_sesi"


async def test_quota_error_returns_error_and_logs(tmp_path):
    gen = FakeGenerate([Exception("429 RESOURCE_EXHAUSTED. You exceeded your current quota")])
    conv, history, *_ = make(tmp_path, gen)
    result = await conv.run(b"", ScriptedMicQueue(UTTER))
    assert result == SessionResult("error", "Kuota Gemini habis atau koneksi gagal")
    assert State.ERROR in history
    assert "RESOURCE_EXHAUSTED" in (tmp_path / "errors.log").read_text(encoding="utf-8")


async def test_other_error_returns_generic_message(tmp_path):
    gen = FakeGenerate([ValueError("model ditolak")])
    conv, *_ = make(tmp_path, gen)
    result = await conv.run(b"", ScriptedMicQueue(UTTER))
    assert result == SessionResult("error", "Koneksi ke Gemini gagal")


async def test_mic_lost_during_session(tmp_path):
    conv, *_ = make(tmp_path, FakeGenerate([]))
    result = await conv.run(b"", ScriptedMicQueue([QUIET, MIC_LOST]))
    assert result.reason == "mic_lost"


async def test_latency_marks_written(tmp_path):
    gen = FakeGenerate([reply("Hi.")])
    conv, *_ = make(tmp_path, gen)
    await conv.run(b"", ScriptedMicQueue(UTTER + NO_SPEECH))
    text = (tmp_path / "latency.csv").read_text()
    for event in ("wake", "speech_end", "reply_text", "first_audio"):
        assert f",{event}," in text


async def test_tool_call_runs_tool_and_speaks_its_phrase(tmp_path):
    box = FakeToolBox()
    gen = FakeGenerate([reply(calls=[("buka_aplikasi", {"nama": "discord"})])])
    conv, _, _, tts = make(tmp_path, gen, toolbox=box)
    await conv.run(b"", ScriptedMicQueue(UTTER + NO_SPEECH))
    assert box.calls == [("buka_aplikasi", {"nama": "discord"})]
    assert tts.spoken == ["Did buka_aplikasi."]


async def test_tool_call_with_model_text_speaks_model_text(tmp_path):
    box = FakeToolBox()
    gen = FakeGenerate([reply("On it!", calls=[("kontrol_media", {"aksi": "next"})])])
    conv, _, _, tts = make(tmp_path, gen, toolbox=box)
    await conv.run(b"", ScriptedMicQueue(UTTER + NO_SPEECH))
    assert tts.spoken == ["On it!"]


async def test_history_after_tool_call_keeps_function_response(tmp_path):
    box = FakeToolBox()
    gen = FakeGenerate([reply(calls=[("buka_aplikasi", {"nama": "x"})]), reply("Sure.")])
    conv, *_ = make(tmp_path, gen, toolbox=box)
    await conv.run(b"", ScriptedMicQueue(UTTER + UTTER + NO_SPEECH))
    contents = gen.calls[1][0]
    assert [c.role for c in contents] == ["user", "model", "user", "model", "user"]
    assert contents[2].parts[0].function_response.name == "buka_aplikasi"


async def test_config_offers_toolbox_functions(tmp_path):
    gen = FakeGenerate([reply("Hi.")])
    conv, *_ = make(tmp_path, gen, toolbox=FakeToolBox())
    await conv.run(b"", ScriptedMicQueue(UTTER + NO_SPEECH))
    names = {d.name for d in gen.calls[0][1].tools[0].function_declarations}
    assert "buka_aplikasi" in names and "akhiri_sesi" in names


def test_system_instruction_is_casual_and_patient():
    from jarvis.conversation import system_instruction

    text = system_instruction("English")
    assert "Take your time" in text
    assert "friend" in text


def test_split_sentences_merges_tiny_fragments():
    from jarvis.conversation import split_sentences

    assert split_sentences("Sure! Opening Discord now. Anything else you need today?") == [
        "Sure! Opening Discord now.",
        "Anything else you need today?",
    ]
    assert split_sentences("Hi.") == ["Hi."]
    assert split_sentences("") == []


async def test_reply_is_spoken_sentence_by_sentence(tmp_path):
    text = "That's a great question, honestly. Let me think about it for a second."
    gen = FakeGenerate([reply(text)])
    conv, _, spk, tts = make(tmp_path, gen)
    await conv.run(b"", ScriptedMicQueue(UTTER + NO_SPEECH))
    assert tts.spoken == ["That's a great question, honestly.", "Let me think about it for a second."]
    assert len(spk.played) == 2


async def test_on_say_receives_spoken_text(tmp_path):
    said = []
    gen = FakeGenerate([reply("Hey there, Fabio!")])
    bus = StateBus()
    conv = Conversation(cfg(tmp_path), FakeSpeaker(), bus, LatencyLog(tmp_path, clock=FakeClock()), FakeTTS(),
                        generate=gen, on_say=said.append)
    await conv.run(b"", ScriptedMicQueue(UTTER + NO_SPEECH))
    assert said == ["Hey there, Fabio!"]


async def test_mode_tidur_tool_ends_session_with_sleep(tmp_path):
    gen = FakeGenerate([reply(calls=["mode_tidur"])])
    conv, _, _, tts = make(tmp_path, gen, toolbox=FakeToolBox())
    result = await conv.run(b"", ScriptedMicQueue(UTTER))
    assert result.reason == "sleep"
    assert "quiet" in tts.spoken[0].lower()


async def test_mode_game_and_normal_end_session_with_mode(tmp_path):
    for mode in ("game", "normal"):
        gen = FakeGenerate([reply(calls=["mode_" + mode])])
        conv, _, _, tts = make(tmp_path, gen, toolbox=FakeToolBox())
        result = await conv.run(b"", ScriptedMicQueue(UTTER))
        assert result.reason == mode
        assert mode in tts.spoken[0].lower()


async def test_asleep_wake_word_without_wake_request_stays_silent(tmp_path):
    gen = FakeGenerate([reply("ignored text")])
    conv, history, spk, tts = make(tmp_path, gen)
    result = await conv.run(b"", ScriptedMicQueue(UTTER + NO_SPEECH), asleep=True)
    assert result.reason == "silence"
    assert tts.spoken == [] and spk.played == []
    assert State.LISTENING not in history
    names = {d.name for d in gen.calls[0][1].tools[0].function_declarations}
    assert names == {"bangun"}


async def test_asleep_bangun_wakes_and_continues(tmp_path):
    gen = FakeGenerate([reply(calls=["bangun"]), reply("Sure thing.")])
    conv, _, _, tts = make(tmp_path, gen)
    result = await conv.run(b"", ScriptedMicQueue(UTTER + NO_SPEECH + UTTER + NO_SPEECH), asleep=True)
    assert tts.spoken[0] == "I'm back! What do you need?"
    assert tts.spoken[1] == "Sure thing."
    assert result.reason == "silence"
    assert conv.woke is True


def soft(level: int) -> bytes:
    return np.full(1280, level, dtype=np.int16).tobytes()


async def test_quiet_voice_heard_with_adaptive_vad_and_boosted(tmp_path):
    from jarvis.audio_utils import AdaptiveVAD

    gen = FakeGenerate([reply("Hi.")])
    bus = StateBus()
    conv = Conversation(
        cfg(tmp_path), FakeSpeaker(), bus, LatencyLog(tmp_path, clock=FakeClock()), FakeTTS(),
        generate=gen, vad=AdaptiveVAD(min_rms=120),
    )
    whisper = [soft(20)] * 3 + [soft(250)] * 3 + [soft(20)] * 10  # ambang tetap 500 tak akan mendengar ini
    await conv.run(b"", ScriptedMicQueue(whisper + [soft(20)] * 7))
    assert len(gen.calls) == 1
    samples = np.frombuffer(gen.calls[0][0][-1].parts[0].inline_data.data[44:], dtype=np.int16)
    assert samples.max() == 2500  # dikuatkan 10x


def test_system_instruction_uses_name_and_current_time():
    from datetime import datetime

    from jarvis.conversation import system_instruction

    text = system_instruction("English", name="Emma", now=datetime(2026, 12, 5, 4, 45))
    assert "You are Emma" in text
    assert "Jarvis" not in text
    assert "Saturday 5 December 2026, 04:45" in text


async def test_sleep_phrase_uses_assistant_name(tmp_path):
    conv, *_ = make(tmp_path, FakeGenerate([]))
    assert "Hey Emma" in conv._phrases["sleep"]


async def test_other_speaker_is_ignored_without_calling_gemini(tmp_path):
    gen = FakeGenerate([reply("Hi.")])
    bus = StateBus()
    tts = FakeTTS()
    conv = Conversation(cfg(tmp_path), FakeSpeaker(), bus, LatencyLog(tmp_path, clock=FakeClock()), tts,
                        generate=gen, voice_check=lambda pcm: False)
    result = await conv.run(b"", ScriptedMicQueue(UTTER + NO_SPEECH))
    assert result.reason == "ignored"
    assert gen.calls == [] and tts.spoken == []


async def test_owner_voice_is_answered(tmp_path):
    gen = FakeGenerate([reply("Hi.")])
    checked = []
    conv = Conversation(cfg(tmp_path), FakeSpeaker(), StateBus(), LatencyLog(tmp_path, clock=FakeClock()), FakeTTS(),
                        generate=gen, voice_check=lambda pcm: checked.append(pcm) or True)
    await conv.run(b"", ScriptedMicQueue(UTTER + NO_SPEECH))
    assert len(gen.calls) == 1 and len(checked) == 1


class DataToolBox(FakeToolBox):
    data_tools = frozenset({"cari_file"})

    def execute(self, name, args):
        self.calls.append((name, dict(args)))
        return "Found: D:\\Kuliah\\laporan.pdf" if name == "cari_file" else f"Did {name}."


async def test_data_tool_result_goes_back_to_gemini_for_answer(tmp_path):
    box = DataToolBox()
    gen = FakeGenerate([reply(calls=[("cari_file", {"nama": "laporan"})]), reply("I found laporan.pdf in Kuliah.")])
    conv, _, _, tts = make(tmp_path, gen, toolbox=box)
    await conv.run(b"", ScriptedMicQueue(UTTER + NO_SPEECH))
    assert len(gen.calls) == 2
    second = gen.calls[1][0]
    assert second[-1].parts[0].function_response.response == {"result": "Found: D:\\Kuliah\\laporan.pdf"}
    assert tts.spoken == ["I found laporan.pdf in Kuliah."]


async def test_data_tool_follow_up_call_is_executed(tmp_path):
    box = DataToolBox()
    gen = FakeGenerate([
        reply(calls=[("cari_file", {"nama": "laporan"})]),
        reply(calls=[("buka_path", {"path": "D:\\Kuliah\\laporan.pdf"})]),
    ])
    conv, _, _, tts = make(tmp_path, gen, toolbox=box)
    await conv.run(b"", ScriptedMicQueue(UTTER + NO_SPEECH))
    assert [c[0] for c in box.calls] == ["cari_file", "buka_path"]
    assert tts.spoken == ["Did buka_path."]


async def test_abaikan_ends_session_silently(tmp_path):
    gen = FakeGenerate([reply(calls=["abaikan"])])
    conv, _, _, tts = make(tmp_path, gen, toolbox=FakeToolBox())
    result = await conv.run(b"", ScriptedMicQueue(UTTER + NO_SPEECH))
    assert result.reason == "ignored" and tts.spoken == []


def test_system_instruction_tells_model_to_ignore_background_voices():
    from jarvis.conversation import system_instruction

    assert "abaikan" in system_instruction("English")


class FakeWakeListener:
    def __init__(self, wake_on_feed):
        self.wake_on_feed = wake_on_feed
        self.fed = 0

    def reset(self):
        self.fed = 0

    def feed(self, pcm):
        self.fed += 1
        return self.fed == self.wake_on_feed


async def test_asleep_local_wake_phrase_wakes_without_gemini(tmp_path):
    gen = FakeGenerate([reply("Sure thing.")])
    conv, _, _, tts = make(tmp_path, gen)
    conv._wake_listener = FakeWakeListener(wake_on_feed=3)  # prefix + 2 potongan mic
    result = await conv.run(b"\x00" * 2560, ScriptedMicQueue(UTTER + UTTER + NO_SPEECH), asleep=True)
    assert tts.spoken[0] == "I'm back! What do you need?"
    assert conv.woke is True
    assert all("bangun" not in {d.name for d in c[1].tools[0].function_declarations} for c in gen.calls)
    assert result.reason == "silence"


async def test_media_playing_checks_voice_before_gemini(tmp_path):
    order = []

    class Gen(FakeGenerate):
        async def __call__(self, contents, config):
            order.append("gemini")
            return await super().__call__(contents, config)

    def check(pcm):
        order.append("suara")
        return True

    gen = Gen([reply("Hi.")])
    conv = Conversation(cfg(tmp_path), FakeSpeaker(), StateBus(), LatencyLog(tmp_path, clock=FakeClock()), FakeTTS(),
                        generate=gen, voice_check=check, others_playing=lambda: True)
    await conv.run(b"", ScriptedMicQueue(UTTER + NO_SPEECH))
    assert order[:2] == ["suara", "gemini"]


async def test_media_playing_other_voice_never_reaches_gemini(tmp_path):
    gen = FakeGenerate([reply("Hi.")])
    conv = Conversation(cfg(tmp_path), FakeSpeaker(), StateBus(), LatencyLog(tmp_path, clock=FakeClock()), FakeTTS(),
                        generate=gen, voice_check=lambda pcm: False, others_playing=lambda: True)
    result = await conv.run(b"", ScriptedMicQueue(UTTER + NO_SPEECH))
    assert result.reason == "ignored" and gen.calls == []


async def test_tool_calls_are_written_to_action_log(tmp_path):
    box = FakeToolBox()
    gen = FakeGenerate([reply(calls=[("putar_spotify", {"kueri": "hati hati di jalan"})])])
    conv, *_ = make(tmp_path, gen, toolbox=box)
    await conv.run(b"", ScriptedMicQueue(UTTER + NO_SPEECH))
    log = (tmp_path / "aksi.log").read_text(encoding="utf-8")
    assert "putar_spotify" in log and "hati hati di jalan" in log


def test_system_instruction_fixes_misheard_titles():
    from jarvis.conversation import system_instruction

    text = system_instruction("English")
    assert "mispronounce" in text and "cari_spotify" in text and "cari_youtube" in text


def scripted_recorder(monkeypatch, n_utterances):
    """Ganti perekam: kembalikan n ucapan lalu hening, dan catat pengaturan tiap rekaman."""
    calls, script = [], [b"\x01" * 3200] * n_utterances + [None]

    async def fake_record(mic_queue, **kw):
        calls.append(kw)
        return script.pop(0)

    monkeypatch.setattr("jarvis.conversation.record_utterance", fake_record)
    return calls


async def test_curhat_mode_gives_more_time_to_pause_and_answers_warmly(tmp_path, monkeypatch):
    from jarvis.conversation import CURHAT_END_SILENCE_S, CURHAT_START_TIMEOUT_S

    rec = scripted_recorder(monkeypatch, 2)
    box = FakeToolBox()
    gen = FakeGenerate([reply(calls=[("mode_curhat", {"aktif": True})]), reply("I'm here. What happened today?"),
                        reply("That sounds exhausting.")])
    conv, _, _, tts = make(tmp_path, gen, toolbox=box)
    await conv.run(b"", ScriptedMicQueue([]))
    assert rec[0]["end_silence_s"] == 0.8
    assert rec[1]["end_silence_s"] == CURHAT_END_SILENCE_S and rec[1]["start_timeout_s"] == CURHAT_START_TIMEOUT_S
    assert tts.spoken[:2] == ["I'm here. What happened today?", "That sounds exhausting."]
    assert box.calls == []  # mode curhat diurus percakapan, bukan ToolBox
    assert "CURHAT MODE" not in gen.calls[0][1].system_instruction
    assert "CURHAT MODE" in gen.calls[1][1].system_instruction


async def test_curhat_mode_remembers_more_of_the_story(tmp_path, monkeypatch):
    scripted_recorder(monkeypatch, 8)
    gen = FakeGenerate([reply(calls=[("mode_curhat", {"aktif": True})])] + [reply(f"Mm, I hear you {i}.") for i in range(8)])
    conv, *_ = make(tmp_path, gen, toolbox=FakeToolBox())
    await conv.run(b"", ScriptedMicQueue([]))
    last = gen.calls[-1][0]
    heard = [c for c in last if c.role == "user" and c.parts and c.parts[0].inline_data is not None]
    assert len(heard) == 8  # semua 8 ucapan ikut diingat (mode biasa hanya 4 giliran terakhir + yang baru)


async def test_curhat_mode_can_be_turned_off(tmp_path, monkeypatch):
    rec = scripted_recorder(monkeypatch, 3)
    gen = FakeGenerate([reply(calls=[("mode_curhat", {"aktif": True})]), reply("Tell me."),
                        reply(calls=[("mode_curhat", {"aktif": False})]), reply("Okay, back to normal."), reply("Sure.")])
    conv, *_ = make(tmp_path, gen, toolbox=FakeToolBox())
    await conv.run(b"", ScriptedMicQueue([]))
    assert rec[2]["end_silence_s"] == 0.8
    assert "CURHAT MODE" not in gen.calls[-1][1].system_instruction


def test_curhat_instruction_is_caring_honest_and_has_crisis_line():
    from jarvis.conversation import system_instruction

    text = system_instruction("English", curhat=True)
    assert "CURHAT MODE" in text
    assert "119" in text and "healing119.id" in text
    assert "mode_curhat" in system_instruction("English")  # mode biasa tahu cara menyalakannya
