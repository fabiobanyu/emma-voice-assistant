import asyncio

from jarvis.audio_io import MIC_LOST
from jarvis.audio_utils import RingBuffer
from jarvis.config import Config, ConfigError
from jarvis.conversation import SessionResult
from jarvis.main import Orchestrator, main
from jarvis.states import State, StateBus


class FakeDetector:
    def __init__(self, wake_at: int):
        self.wake_at = wake_at
        self.calls = 0
        self.reset_called = False

    def process(self, chunk):
        self.calls += 1
        return self.calls == self.wake_at

    def reset(self):
        self.reset_called = True


class FakeConversation:
    def __init__(self, mic_queue, result=SessionResult("user_ended"), arrive=()):
        self.mic_queue = mic_queue
        self.result = result
        self.arrive = arrive
        self.prebuffer = None

    async def run(self, prebuffer, mic_queue, asleep=False):
        self.prebuffer = prebuffer
        for chunk in self.arrive:  # suara yang masuk selama sesi (termasuk suara Jarvis)
            mic_queue.put_nowait(chunk)
        return self.result


def build(wake_at=3, result=SessionResult("user_ended"), arrive=(b"x" * 2560,)):
    q: asyncio.Queue[bytes] = asyncio.Queue()
    det = FakeDetector(wake_at)
    conv = FakeConversation(q, result, arrive)
    bus = StateBus()
    reopened = []

    async def reopen():
        reopened.append(1)

    orch = Orchestrator(
        Config("k", "m", 0.5, 8.0, "logs"), q, det, lambda: conv, bus, RingBuffer(64000), reopen_mic=reopen
    )
    return orch, q, det, conv, bus, reopened


async def test_wake_starts_conversation_with_prebuffer():
    orch, _, _, conv, _, _ = build(wake_at=3)
    chunks = [bytes([i]) * 2560 for i in range(30)]
    for c in chunks[:3]:
        await orch.step(c)
    assert conv.prebuffer == b"".join(chunks[:3])[-64000:]


async def test_prebuffer_is_capped_at_two_seconds():
    orch, _, _, conv, _, _ = build(wake_at=30)
    chunks = [bytes([i]) * 2560 for i in range(30)]
    for c in chunks:
        await orch.step(c)
    assert len(conv.prebuffer) == 64000
    assert conv.prebuffer == b"".join(chunks)[-64000:]


async def test_chunks_during_session_not_sent_to_detector():
    orch, q, det, _, _, _ = build(wake_at=1)
    await orch.step(b"a" * 2560)
    assert det.calls == 1


async def test_mic_queue_cleared_and_detector_reset_after_session():
    orch, q, det, _, bus, _ = build(wake_at=1)
    await orch.step(b"a" * 2560)
    assert q.empty() and det.reset_called
    assert bus.current == State.IDLE


async def test_mic_lost_during_session_reopens_mic():
    orch, q, _, _, _, reopened = build(wake_at=1, result=SessionResult("mic_lost", "Mikrofon terputus"), arrive=())
    await orch.step(b"a" * 2560)
    assert reopened == [1]


async def test_error_result_is_printed(capsys):
    orch, *_ = build(wake_at=1, result=SessionResult("error", "Kuota Gemini habis atau koneksi gagal"))
    await orch.step(b"a" * 2560)
    assert "Kuota Gemini habis" in capsys.readouterr().out


async def test_mic_lost_while_idle_reopens_mic():
    orch, q, det, _, _, reopened = build(wake_at=99)
    await orch.step(MIC_LOST)
    assert reopened == [1]
    assert det.calls == 0


def test_main_returns_1_on_missing_key(monkeypatch, capsys):
    def raise_config_error():
        raise ConfigError("GEMINI_API_KEY belum diisi. Salin .env.example menjadi .env")

    monkeypatch.setattr("jarvis.main.load_config", raise_config_error)
    assert main() == 1
    assert ".env" in capsys.readouterr().out


async def test_idle_mic_timeout_reopens_mic():
    q: asyncio.Queue[bytes] = asyncio.Queue()
    reopened = []

    async def reopen():
        reopened.append(1)

    orch = Orchestrator(
        Config("k", "m", 0.5, 8.0, "logs"), q, FakeDetector(99), lambda: None, StateBus(),
        RingBuffer(64000), reopen_mic=reopen, mic_timeout_s=0.05,
    )
    task = asyncio.create_task(orch.run_forever())
    await asyncio.sleep(0.15)
    task.cancel()
    assert len(reopened) >= 1


async def test_audio_failure_after_session_reopens():
    q: asyncio.Queue[bytes] = asyncio.Queue()
    reopened = []

    async def reopen():
        reopened.append(1)

    orch = Orchestrator(
        Config("k", "m", 0.5, 8.0, "logs"), q, FakeDetector(1), lambda: FakeConversation(q, arrive=()),
        StateBus(), RingBuffer(64000), reopen_mic=reopen, audio_failed=lambda: True,
    )
    await orch.step(b"a" * 2560)
    assert reopened == [1]


def test_check_api_key_invalid_raises_config_error():
    import pytest
    from google.genai import errors

    from jarvis.main import check_api_key

    def get_model(name):
        raise errors.ClientError(400, {"error": {"code": 400, "message": "API key not valid", "status": "INVALID_ARGUMENT"}})

    with pytest.raises(ConfigError, match=r"\.env"):
        check_api_key(Config("k", "m", 0.5, 8.0, "logs"), get_model)


def test_check_api_key_unknown_model_raises_config_error():
    import pytest
    from google.genai import errors

    from jarvis.main import check_api_key

    def get_model(name):
        raise errors.ClientError(404, {"error": {"code": 404, "message": "not found", "status": "NOT_FOUND"}})

    with pytest.raises(ConfigError, match="GEMINI_MODEL"):
        check_api_key(Config("k", "m", 0.5, 8.0, "logs"), get_model)


def test_check_api_key_network_down_only_warns(capsys):
    from jarvis.main import check_api_key

    def get_model(name):
        raise OSError("getaddrinfo failed")

    check_api_key(Config("k", "m", 0.5, 8.0, "logs"), get_model)
    assert "internet" in capsys.readouterr().out.lower()


def test_main_returns_1_on_startup_failure(monkeypatch, capsys):
    monkeypatch.setattr("jarvis.main.load_config", lambda: Config("k", "m", 0.5, 8.0, "logs", overlay=False))
    monkeypatch.setattr("jarvis.main.check_api_key", lambda cfg: None)
    monkeypatch.setattr("jarvis.main.already_running", lambda name: False)  # Emma asli mungkin sedang jalan

    def boom(threshold):
        raise RuntimeError("unduh model wake word gagal")

    monkeypatch.setattr("jarvis.wakeword.WakeDetector", boom)
    monkeypatch.setattr("jarvis.wakeword.NameWakeDetector", lambda name: boom(0))
    assert main() == 1
    assert "unduh model wake word gagal" in capsys.readouterr().out


async def test_greet_speaks_greeting_for_hour():
    from jarvis.main import greet
    from tests.fakes import FakeSpeaker, FakeTTS

    spk, tts = FakeSpeaker(), FakeTTS()
    await greet(spk, tts, hour=22)
    assert tts.spoken[0].startswith("Good night, sir")
    assert spk.played == [tts.spoken[0].encode()]


async def test_toggle_sleep_and_asleep_passed_to_conversation():
    q: asyncio.Queue[bytes] = asyncio.Queue()
    seen = []

    class Conv:
        woke = False

        async def run(self, prebuffer, mic_queue, asleep=False):
            seen.append(asleep)
            return SessionResult("silence")

    bus = StateBus()
    orch = Orchestrator(Config("k", "m", 0.5, 8.0, "logs"), q, FakeDetector(1), lambda: Conv(), bus, RingBuffer(64000))
    orch.toggle_sleep()
    assert bus.current == State.SLEEPING
    await orch.step(b"a" * 2560)
    assert seen == [True]
    assert bus.current == State.SLEEPING


async def test_sleep_result_puts_jarvis_to_sleep_and_woke_wakes():
    q: asyncio.Queue[bytes] = asyncio.Queue()

    class SleepConv:
        woke = False

        async def run(self, prebuffer, mic_queue, asleep=False):
            return SessionResult("sleep")

    bus = StateBus()
    det = FakeDetector(1)
    orch = Orchestrator(Config("k", "m", 0.5, 8.0, "logs"), q, det, lambda: SleepConv(), bus, RingBuffer(64000))
    await orch.step(b"a" * 2560)
    assert orch.asleep is True and bus.current == State.SLEEPING

    class WakeConv:
        woke = True

        async def run(self, prebuffer, mic_queue, asleep=False):
            return SessionResult("silence")

    orch._make_conversation = lambda: WakeConv()
    det.calls, det.wake_at = 0, 1
    await orch.step(b"a" * 2560)
    assert orch.asleep is False and bus.current == State.IDLE


async def test_toggle_sleep_cancels_running_session():
    q: asyncio.Queue[bytes] = asyncio.Queue()
    stopped = []

    class Slow:
        woke = False

        async def run(self, prebuffer, mic_queue, asleep=False):
            await asyncio.sleep(10)

    orch = Orchestrator(Config("k", "m", 0.5, 8.0, "logs"), q, FakeDetector(1), lambda: Slow(), StateBus(),
                        RingBuffer(64000), stop_audio=lambda: stopped.append(1))
    task = asyncio.create_task(orch.step(b"a" * 2560))
    await asyncio.sleep(0.05)
    orch.toggle_sleep()
    await asyncio.wait_for(task, 1)
    assert orch.asleep is True and stopped == [1]


async def test_talk_now_starts_session_without_wake_word_and_without_old_audio():
    orch, _, det, conv, bus, _ = build(wake_at=999)
    await orch.step(b"\x01" * 2560)  # suara lama sebelum tombol ditekan
    orch.asleep = True
    orch.talk_now()
    await orch.step(b"\x02" * 2560)
    assert conv.prebuffer == b""
    assert orch.asleep is False
    await orch.step(b"\x03" * 2560)  # tombol hanya berlaku sekali
    assert det.calls == 2


def test_status_text_names_assistant_and_hotkey():
    from jarvis.main import status_text

    idle = status_text(State.IDLE, "Emma")
    assert "Hey Emma" in idle and "Ctrl+Alt+K" in idle
    assert "Hey Emma" in status_text(State.SLEEPING, "Emma")


async def test_discard_pending_drops_queued_audio_and_resets_detector():
    orch, q, det, _, _, _ = build(wake_at=999)
    for _ in range(5):
        q.put_nowait(b"\x01" * 2560)  # suara sapaan Emma sendiri
    orch.discard_pending()
    assert q.empty() and det.reset_called


async def test_game_session_result_turns_game_mode_on_and_normal_off():
    orch, _, _, _, _, _ = build(wake_at=1, result=SessionResult("game"))
    modes = []
    orch._on_mode = modes.append
    await orch.step(b"x" * 2560)
    assert orch.game and modes == ["game"]
    orch.asleep = True
    orch.set_game(False)
    assert not orch.game and not orch.asleep and modes == ["game", "normal"]
    orch.toggle_game()
    assert orch.game
