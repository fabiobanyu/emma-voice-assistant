"""Putar contoh beberapa suara Kokoro supaya bisa dipilih.

Jalankan:  python scripts/coba_suara.py
Lalu isi TTS_VOICE di .env dengan nama suara pilihanmu.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jarvis.audio_io import Speaker  # noqa: E402
from jarvis.tts import KOKORO_MODEL, KOKORO_VOICES, MODELS_DIR, KokoroTTS  # noqa: E402

CANDIDATES = [
    ("am_puck", "Hey Fabio! Number one here. Upbeat and ready to roll, what are we doing today?"),
    ("am_michael", "Hey Fabio, number two speaking. Relaxed and friendly, happy to help anytime."),
    ("bm_fable", "Good evening, sir. Number three here, a British voice with a bit of charm."),
    ("af_heart", "Hi Fabio! I'm number four. Warm, cheerful, and always in a good mood!"),
]


def main() -> None:
    spk = None
    for i, (voice, line) in enumerate(CANDIDATES, start=1):
        tts = KokoroTTS(MODELS_DIR / KOKORO_MODEL, MODELS_DIR / KOKORO_VOICES, voice=voice)
        pcm, rate = tts.synthesize(line)
        if spk is None:
            spk = Speaker(samplerate=rate)
        print(f"{i}. {voice}")
        spk.play(pcm)
        while spk.is_playing():
            time.sleep(0.1)
        time.sleep(0.6)
    spk.close()


if __name__ == "__main__":
    main()
