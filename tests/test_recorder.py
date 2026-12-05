import asyncio

import numpy as np
import pytest

from jarvis.audio_io import MIC_LOST
from jarvis.recorder import MicLost, record_utterance

LOUD = (np.ones(1280, dtype=np.int16) * 3000).tobytes()
QUIET = np.zeros(1280, dtype=np.int16).tobytes()


def queue_of(*chunks):
    q: asyncio.Queue[bytes] = asyncio.Queue()
    for c in chunks:
        q.put_nowait(c)
    return q


async def rec(q, **kw):
    args = dict(speech_rms=500, start_timeout_s=1.0, end_silence_s=0.4, max_s=3.0, mic_timeout_s=0.2)
    args.update(kw)
    return await record_utterance(q, **args)


async def test_records_until_silence_after_speech():
    q = queue_of(QUIET, LOUD, LOUD, QUIET, QUIET, QUIET, QUIET, QUIET, LOUD)
    audio = await rec(q)
    # 1 potongan pre-roll hening + 2 bicara + 5 hening (0.4 s) — berhenti sebelum LOUD terakhir
    assert audio == QUIET + LOUD + LOUD + QUIET * 5
    assert q.qsize() == 1


async def test_returns_none_when_no_speech_before_timeout():
    q = queue_of(*([QUIET] * 14))  # 14 x 80 ms = 1.12 s > 1.0 s
    assert await rec(q) is None


async def test_prefix_is_prepended():
    q = queue_of(LOUD, *([QUIET] * 5))
    audio = await rec(q, prefix=b"PFX!")
    assert audio.startswith(b"PFX!")


async def test_speech_at_end_of_prefix_counts_as_started():
    # "Hey Jarvis halo" diucapkan sekaligus: ucapan sudah ada di ujung prefix
    q = queue_of(*([QUIET] * 5))
    audio = await rec(q, prefix=QUIET + LOUD)
    assert audio == QUIET + LOUD + QUIET * 5


async def test_stops_at_max_duration():
    q = queue_of(*([LOUD] * 50))
    audio = await rec(q, max_s=0.8)
    assert len(audio) == len(LOUD) * 10


async def test_mic_lost_sentinel_raises():
    with pytest.raises(MicLost):
        await rec(queue_of(QUIET, MIC_LOST))


async def test_silent_mic_stream_raises_mic_lost():
    with pytest.raises(MicLost):
        await rec(queue_of())


async def test_custom_vad_decides_what_is_speech():
    # QUIET dianggap bicara oleh vad khusus; ambang tetap diabaikan
    q = queue_of(LOUD, QUIET, QUIET, LOUD, LOUD, LOUD, LOUD, LOUD)
    audio = await rec(q, vad=lambda chunk: chunk == QUIET)
    assert audio == LOUD + QUIET + QUIET + LOUD * 5
