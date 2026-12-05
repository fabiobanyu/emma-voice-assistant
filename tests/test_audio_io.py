import asyncio

from jarvis.audio_io import MIC_LOST, MicStream, Speaker, open_mic_with_retry
from tests.fakes import FakeClock, FakeMic, FakeOutStream, fake_sleep


async def test_open_mic_retries_until_available():
    attempts = []

    def make_mic():
        attempts.append(1)
        return FakeMic(fail=len(attempts) < 3)

    messages = []
    mic = await open_mic_with_retry(make_mic, messages.append, retry_s=5.0, sleep=fake_sleep)
    assert len(attempts) == 3
    assert mic.started is True
    assert messages == ["Mikrofon tidak ditemukan, mencoba lagi dalam 5 detik"] * 2


def test_speaker_is_playing_reflects_queue():
    spk = Speaker(samplerate=24000, stream=FakeOutStream())
    assert spk.is_playing() is False
    spk.play(b"\x00\x00" * 2400)
    assert spk.is_playing() is True
    spk.flush()
    assert spk.is_playing() is False
    spk.close()


def test_speaker_stops_playing_after_audio_duration():
    clock = FakeClock()
    spk = Speaker(samplerate=24000, stream=FakeOutStream(), clock=clock)
    spk.play(b"\x00\x00" * 24000)  # 1 detik
    clock.advance(0.9)
    assert spk.is_playing() is True
    clock.advance(0.2)
    assert spk.is_playing() is False
    spk.close()


def test_speaker_writes_audio_to_stream():
    out = FakeOutStream()
    spk = Speaker(samplerate=24000, stream=out)
    spk.play(b"\x01\x00" * 10)
    spk.close()  # close menunggu antrean selesai ditulis
    assert b"".join(out.written) == b"\x01\x00" * 10


async def test_mic_lost_sentinel_when_stream_finishes():
    q: asyncio.Queue[bytes] = asyncio.Queue()
    mic = MicStream(q, asyncio.get_running_loop())
    mic._on_finished()
    await asyncio.sleep(0)
    assert q.get_nowait() == MIC_LOST


def test_speaker_write_error_marks_failed():
    import time as _t

    from tests.fakes import FailingOutStream

    spk = Speaker(samplerate=24000, stream=FailingOutStream())
    spk.play(b"\x00\x00" * 2400)
    for _ in range(50):
        if spk.failed:
            break
        _t.sleep(0.01)
    assert spk.failed is True
    assert spk.is_playing() is False
    spk.close()


async def test_open_mic_calls_before_retry_each_retry():
    attempts, reinit = [], []

    def make_mic():
        attempts.append(1)
        return FakeMic(fail=len(attempts) < 3)

    await open_mic_with_retry(make_mic, lambda m: None, sleep=fake_sleep, before_retry=lambda: reinit.append(1))
    assert len(reinit) == 2


async def test_mic_on_chunk_hook_receives_audio():
    seen = []
    q: asyncio.Queue[bytes] = asyncio.Queue()
    mic = MicStream(q, asyncio.get_running_loop(), on_chunk=seen.append)
    mic._callback(b"\x01\x00" * 4, 4, None, None)
    await asyncio.sleep(0)
    assert seen == [b"\x01\x00" * 4]
    assert q.get_nowait() == b"\x01\x00" * 4
