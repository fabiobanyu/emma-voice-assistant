"""Merekam satu ucapan dari antrean mic: mulai saat ada suara, berhenti saat hening."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable

from jarvis.audio_io import MIC_LOST
from jarvis.audio_utils import is_speech

CHUNK_S = 0.08  # setiap potongan mic = 1280 sampel @ 16 kHz
PREROLL_CHUNKS = 4  # ~0.3 s hening sebelum ucapan ikut disimpan


class MicLost(Exception):
    """Stream mic berhenti (dicabut, atau tidak ada potongan masuk)."""


async def record_utterance(
    mic_queue: asyncio.Queue[bytes],
    *,
    speech_rms: float,
    start_timeout_s: float,
    end_silence_s: float = 0.8,
    max_s: float = 60.0,  # batas aman; normalnya rekaman berhenti karena hening
    prefix: bytes = b"",
    mic_timeout_s: float = 2.0,
    vad: Callable[[bytes], bool] | None = None,
) -> bytes | None:
    """Kembalikan audio PCM int16 (prefix + ucapan), atau None bila tidak ada ucapan.

    Waktu dihitung dari jumlah potongan mic (real-time), bukan jam dinding.
    Bila ujung prefix sudah berisi ucapan, perekaman dianggap sudah dimulai.
    `vad` (bila ada) menggantikan ambang tetap speech_rms.
    """
    if vad is None:
        def vad(chunk: bytes) -> bool:
            return is_speech(chunk, speech_rms)

    started = bool(prefix) and vad(prefix[-2560:])
    buf = bytearray(prefix)
    preroll: deque[bytes] = deque(maxlen=PREROLL_CHUNKS)
    waited = 0.0
    spoken = 0.0
    silent = 0.0

    while True:
        try:
            chunk = await asyncio.wait_for(mic_queue.get(), timeout=mic_timeout_s)
        except TimeoutError:
            raise MicLost("Mikrofon tidak mengirim suara") from None
        if chunk == MIC_LOST:
            raise MicLost("Mikrofon terputus")

        speaking = vad(chunk)
        if not started:
            if not speaking:
                preroll.append(chunk)
                waited += CHUNK_S
                if waited > start_timeout_s:
                    return None
                continue
            started = True
            buf.extend(b"".join(preroll))

        buf.extend(chunk)
        spoken += CHUNK_S
        silent = 0.0 if speaking else silent + CHUNK_S
        if silent >= end_silence_s - 1e-9 or spoken >= max_s - 1e-9:
            return bytes(buf)
