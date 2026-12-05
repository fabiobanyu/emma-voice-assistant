"""Cek manual: rekam 3 detik dari mikrofon, cetak RMS, lalu putar ulang.

Jalankan dari folder proyek:  python scripts/cek_mic.py
"""

from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402

from jarvis.audio_io import MIC_LOST, MicStream, MicUnavailable, Speaker  # noqa: E402

SECONDS = 3


async def main() -> int:
    q: asyncio.Queue[bytes] = asyncio.Queue()
    mic = MicStream(q, asyncio.get_running_loop())
    try:
        mic.start()
    except MicUnavailable as e:
        print(f"GAGAL: {e}. Cek Settings > System > Sound > Input.")
        return 1
    print(f"Merekam {SECONDS} detik... bicaralah sekarang.")
    chunks: list[bytes] = []
    end = time.monotonic() + SECONDS
    while time.monotonic() < end:
        chunk = await q.get()
        if chunk == MIC_LOST:
            print("GAGAL: mikrofon terputus saat merekam.")
            return 1
        chunks.append(chunk)
    mic.stop()

    audio = b"".join(chunks)
    samples = np.frombuffer(audio, dtype=np.int16).astype(np.float64)
    rms = float(np.sqrt(np.mean(samples**2))) if samples.size else 0.0
    print(f"RMS rata-rata: {rms:.0f} (ambang deteksi ucapan: 500)")

    print("Memutar ulang...")
    spk = Speaker(samplerate=16000)
    spk.play(audio)
    while spk.is_playing():
        await asyncio.sleep(0.1)
    spk.close()
    print("Selesai. Kalau suaramu terdengar jelas, mic dan speaker siap.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
