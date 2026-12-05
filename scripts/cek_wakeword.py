"""Diagnosa: volume mic dan skor "Hey Jarvis" untuk beberapa penguatan (gain) sekaligus.

Jalankan:  python scripts/cek_wakeword.py [--device N]   lalu ucapkan "Hey Jarvis" beberapa kali.
"""

from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
from openwakeword.model import Model  # noqa: E402

SECONDS = 20
GAINS = (1.0, 4.0, 8.0, 12.0)


async def main() -> None:
    import sounddevice as sd

    device = int(sys.argv[sys.argv.index("--device") + 1]) if "--device" in sys.argv else None
    models = {g: Model(wakeword_models=["hey_jarvis"], inference_framework="onnx") for g in GAINS}
    q: asyncio.Queue[bytes] = asyncio.Queue()
    loop = asyncio.get_running_loop()
    stream = sd.RawInputStream(samplerate=16000, blocksize=1280, channels=1, dtype="int16", device=device,
                               callback=lambda d, f, t, s: loop.call_soon_threadsafe(q.put_nowait, bytes(d)))
    stream.start()
    print(f"Mic: {sd.query_devices(device, 'input')['name']}. Ucapkan 'Hey Jarvis' beberapa kali.", flush=True)
    best = {g: 0.0 for g in GAINS}
    peak_rms = 0.0
    end = time.monotonic() + SECONDS
    while time.monotonic() < end:
        s = np.frombuffer(await q.get(), dtype=np.int16).astype(np.float32)
        peak_rms = max(peak_rms, float(np.sqrt(np.mean(s ** 2))))
        for g, m in models.items():
            amp = np.clip(s * g, -32768, 32767).astype(np.int16)
            best[g] = max(best[g], max(m.predict(amp).values()))
    stream.stop()
    print(f"Volume puncak: {peak_rms:.0f}")
    for g in GAINS:
        print(f"gain x{g:g}: skor maks {best[g]:.2f}")


asyncio.run(main())
