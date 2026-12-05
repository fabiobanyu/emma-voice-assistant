"""Diagnosa: rekam 5 detik dari mic default lalu minta Gemini menuliskan apa yang terdengar."""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import sounddevice as sd  # noqa: E402
from google import genai  # noqa: E402
from google.genai import types  # noqa: E402

from jarvis.config import load_config  # noqa: E402
from jarvis.conversation import pcm_to_wav  # noqa: E402

print("Merekam 5 detik... ucapkan: 'Hey Jarvis, what time is it?'", flush=True)
audio = sd.rec(int(5 * 16000), samplerate=16000, channels=1, dtype="int16")
sd.wait()
pcm = audio.astype(np.int16).tobytes()
print(f"RMS rata-rata: {float(np.sqrt(np.mean(audio.astype(np.float64) ** 2))):.0f}")
cfg = load_config()
t = time.time()
client = genai.Client(api_key=cfg.api_key)
r = client.models.generate_content(
    model=cfg.model,
    contents=[types.Part.from_bytes(data=pcm_to_wav(pcm), mime_type="audio/wav"),
              "Transcribe exactly what is said in this audio. Then on a new line rate the audio clarity 1-10."],
)
print(f"Gemini mendengar ({time.time() - t:.1f} s): {r.text.strip()}")
