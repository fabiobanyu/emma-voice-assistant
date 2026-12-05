"""Diagnosa: apa yang didengar Vosk selama 25 detik (dengan & tanpa penguatan). Ucapkan "Hey Emma" beberapa kali."""

from __future__ import annotations

import json
import queue
import sys
import time
from pathlib import Path

import numpy as np
import sounddevice as sd
from vosk import KaldiRecognizer, Model, SetLogLevel

SetLogLevel(-1)
ROOT = Path(__file__).resolve().parent.parent
model = Model(str(ROOT / "models" / "vosk-model-small-en-us-0.15"))
g1 = json.dumps(["hey emma", "emma", "[unk]"])
g2 = json.dumps(["hey emma", "hi emma", "a emma", "emma", "hey", "hi", "[unk]"])
recs = {"g1": KaldiRecognizer(model, 16000, g1), "g2": KaldiRecognizer(model, 16000, g2),
        "bebas": KaldiRecognizer(model, 16000)}
q: queue.Queue[bytes] = queue.Queue()
stream = sd.RawInputStream(samplerate=16000, blocksize=1280, channels=1, dtype="int16",
                           callback=lambda d, f, t, s: q.put(bytes(d)))
stream.start()
print("MULAI - ucapkan 'Hey Emma' 5 kali, jeda 3 detik (45 detik).", flush=True)
SECONDS = 45
end = time.monotonic() + SECONDS
peak = 0.0
cpu = 0.0
while time.monotonic() < end:
    chunk = q.get()
    peak = max(peak, float(np.sqrt(np.mean(np.frombuffer(chunk, np.int16).astype(np.float64) ** 2))))
    for name, rec in recs.items():
        t = time.perf_counter()
        if rec.AcceptWaveform(chunk):
            text = json.loads(rec.Result()).get("text", "")
            if text and text != "[unk]":
                print(f"{time.monotonic() - end + SECONDS:5.1f}s [{name}] {text}", flush=True)
        cpu += time.perf_counter() - t
stream.stop()
for name, rec in recs.items():
    text = json.loads(rec.FinalResult()).get("text", "")
    if text and text != "[unk]":
        print(f"  akhir [{name}] {text}")
print(f"Volume puncak: {peak:.0f}; waktu proses per detik audio (3 pengenal): {cpu / SECONDS * 1000:.0f} ms")
