"""Uji pendeteksi panggilan dengan suara sintetis (Kokoro, beberapa logat), tanpa mic.

Positif: "Hey/Hi/Hello/Halo/Okay Emma" dan "Emma" saja -> harus terpicu.
Negatif: kalimat obrolan/video, termasuk yang menyebut "Emma" di tengah kalimat -> tidak boleh terpicu.
Jalankan:  python scripts/uji_wake.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
from vosk import KaldiRecognizer, SetLogLevel  # noqa: E402

from jarvis.tts import KOKORO_MODEL, KOKORO_VOICES, MODELS_DIR, KokoroTTS  # noqa: E402
from jarvis.vosk_model import get_model  # noqa: E402
from jarvis.wakeword import VOSK_MODEL_DIR, NameWakeDetector, wake_grammar  # noqa: E402

VOICES = ["am_michael", "am_puck", "bm_george", "af_heart", "bf_emma", "af_bella"]
POSITIVE = ["Hey Emma.", "Hi Emma.", "Hello Emma.", "Halo Emma.", "Okay Emma.", "Emma."]
NEGATIVE = [
    "Emma Watson starred in the Harry Potter movies for ten years.",
    "I told Emma that the meeting was moved to Thursday afternoon.",
    "Hey everyone, welcome back to the channel, today we are playing GTA six.",
    "Okay so the next level is really hard, let me try again.",
    "Hello guys, jangan lupa like dan subscribe ya.",
    "My sister Emma loves cooking spicy noodles.",
    "Hi there, can you hear me, the mic was muted.",
    "Did you see what Emma posted on Instagram yesterday?",
    "The weather today is sunny with a chance of rain later.",
    "Halo semuanya, kita lanjut mabar malam ini.",
    "Gemma and Emily are coming to the party tonight.",
    "Okay emma, no wait, I mean Anna, sorry about that.",
]


def to_16k(pcm: bytes, rate: int) -> bytes:
    x = np.frombuffer(pcm, dtype=np.int16).astype(np.float64)
    n = int(len(x) * 16000 / rate)
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.int16).tobytes()


def triggers(det: NameWakeDetector, pcm: bytes) -> bool:
    silence = bytes(16000)  # 0,5 s hening sebelum & sesudah
    audio = silence + pcm + silence * 3
    hit = False
    for i in range(0, len(audio), 2560):
        hit = det.process(audio[i : i + 2560]) or hit
    det.reset()
    return hit


def main() -> None:
    SetLogLevel(0)  # tampilkan peringatan kata yang tak ada di kosakata
    rec = KaldiRecognizer(get_model(str(ROOT / VOSK_MODEL_DIR)), 16000, json.dumps(wake_grammar("Emma")))
    rec.SetWords(True)
    SetLogLevel(-1)
    det = NameWakeDetector("Emma", recognizer=rec, cooldown_s=0.0)
    pos_hits, neg_hits = {}, []
    for voice in VOICES:
        tts = KokoroTTS(ROOT / MODELS_DIR / KOKORO_MODEL, ROOT / MODELS_DIR / KOKORO_VOICES, voice=voice)
        for text in POSITIVE:
            pcm, rate = tts.synthesize(text)
            pos_hits.setdefault(text, []).append(triggers(det, to_16k(pcm, rate)))
        for text in NEGATIVE:
            pcm, rate = tts.synthesize(text)
            if triggers(det, to_16k(pcm, rate)):
                neg_hits.append(f"{voice}: {text}")
    print("PANGGILAN (harus terpicu):")
    for text, hits in pos_hits.items():
        print(f"  {text:12s} {sum(hits)}/{len(hits)}")
    total = len(VOICES) * len(NEGATIVE)
    print(f"PEMICU PALSU: {len(neg_hits)} dari {total} kalimat bukan panggilan")
    for line in neg_hits:
        print("  ", line)


if __name__ == "__main__":
    main()
