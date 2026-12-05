"""Rekam sidik suara pemilik PC supaya Emma hanya menanggapi suaramu.

Jalankan:  python scripts/rekam_suara.py
Bicaralah bebas (bahasa apa saja, suara biasa) selama 35 detik, misalnya ceritakan harimu atau
bacakan teks apa pun. Hasilnya disimpan di models/sidik_suara.json.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import sounddevice as sd  # noqa: E402

from jarvis.audio_utils import AdaptiveVAD  # noqa: E402
from jarvis.tts import KOKORO_MODEL, KOKORO_VOICES, MODELS_DIR, KokoroTTS, PiperTTS  # noqa: E402
from jarvis.voiceprint import (  # noqa: E402
    VOICEPRINT_FILE,
    choose_threshold,
    cosine_distance,
    make_embedder,
    mean_vector,
)

SECONDS = 35
CHUNK = 1280  # 80 ms
OTHER_VOICES = ["am_michael", "am_puck", "bm_george", "af_heart", "bf_emma", "af_bella"]
OTHER_TEXT = [
    "Hey Emma, can you play some music on Spotify for me please?",
    "Halo, tolong bukain YouTube dong, aku mau nonton live sekarang.",
]


def speech_segments(pcm: bytes, min_s: float = 1.5, max_s: float = 4.0) -> list[bytes]:
    """Potong rekaman jadi ruas ucapan 1,5–4 detik (jeda pendek < 0,6 s tetap satu ruas)."""
    vad = AdaptiveVAD(min_rms=120)
    chunks = [pcm[i : i + CHUNK * 2] for i in range(0, len(pcm), CHUNK * 2)]
    flags = [vad.is_speech(c) for c in chunks]
    segments, current, gap = [], [], 0
    for c, speaking in zip(chunks, flags):
        if speaking:
            current.append(c)
            gap = 0
        elif current:
            gap += 1
            current.append(c)
            if gap >= 8:
                segments.append(current[:-gap])
                current, gap = [], 0
        if len(current) * 0.08 >= max_s:
            segments.append(current)
            current, gap = [], 0
    if current:
        segments.append(current)
    return [b"".join(s) for s in segments if len(s) * 0.08 >= min_s]


def record_after_speech_starts(wait_s: float = 60.0) -> bytes:
    """Tunggu sampai pengguna mulai bicara (maks wait_s), lalu rekam SECONDS detik (ikut 1 detik sebelumnya)."""
    import queue
    from collections import deque

    q: queue.Queue[bytes] = queue.Queue()
    vad = AdaptiveVAD(min_rms=120)
    before: deque[bytes] = deque(maxlen=12)
    with sd.RawInputStream(samplerate=16000, blocksize=CHUNK, channels=1, dtype="int16",
                           callback=lambda d, f, t, s: q.put(bytes(d))):
        print("Menunggu kamu mulai bicara...", flush=True)
        run, waited = 0, 0.0
        while run < 3:
            chunk = q.get()
            before.append(chunk)
            run = run + 1 if vad.is_speech(chunk) else 0
            waited += 0.08
            if waited > wait_s:
                print("Tidak terdengar suara apa pun.")
                sys.exit(1)
        print(f"MEREKAM {SECONDS} detik...", flush=True)
        out = list(before)
        for _ in range(int(SECONDS / 0.08)):
            out.append(q.get())
    return b"".join(out)


def to_16k(pcm: bytes, rate: int) -> bytes:
    x = np.frombuffer(pcm, dtype=np.int16).astype(np.float64)
    n = int(len(x) * 16000 / rate)
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.int16).tobytes()


def main() -> None:
    print("Memuat model...", flush=True)
    embed = make_embedder(ROOT / "models" / "vosk-model-small-en-us-0.15", ROOT / "models" / "vosk-model-spk-0.4")
    pcm = record_after_speech_starts()
    rms = [float(np.sqrt(np.mean(np.frombuffer(pcm[i : i + 2560], np.int16).astype(np.float64) ** 2)))
           for i in range(0, len(pcm), 2560)]
    print(f"Volume: median {np.median(rms):.0f}, puncak {max(rms):.0f}")
    import wave

    with wave.open(str(ROOT / "logs" / "rekaman_sidik_suara.wav"), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000), w.writeframes(pcm)
    segments = speech_segments(pcm)
    vectors = [v for v in (embed(s) for s in segments) if v is not None]
    print(f"Ruas ucapan terpakai: {len(vectors)} dari {len(segments)}")
    if len(vectors) < 4:
        print("Ucapan terlalu sedikit. Ulangi dan bicaralah lebih banyak / lebih dekat ke mic.")
        sys.exit(1)

    owner = [cosine_distance(v, mean_vector(vectors[:i] + vectors[i + 1 :])) for i, v in enumerate(vectors)]
    center = mean_vector(vectors)

    others = []
    kokoro_files = (MODELS_DIR / KOKORO_MODEL, MODELS_DIR / KOKORO_VOICES)
    if all(p.exists() for p in kokoro_files):
        for voice in OTHER_VOICES:
            tts = KokoroTTS(*kokoro_files, voice=voice)
            for text in OTHER_TEXT:
                out, rate = tts.synthesize(text)
                vec = embed(to_16k(out, rate))
                if vec is not None:
                    others.append(cosine_distance(vec, center))
    piper_path = MODELS_DIR / "id_ID-news_tts-medium.onnx"
    if piper_path.exists():
        piper = PiperTTS(piper_path)
        for text in OTHER_TEXT:
            out, rate = piper.synthesize(text)
            vec = embed(to_16k(out, rate))
            if vec is not None:
                others.append(cosine_distance(vec, center))

    threshold = choose_threshold(owner, others) if others else max(owner) * 1.2
    print(f"Jarak suaramu   : {', '.join(f'{d:.2f}' for d in sorted(owner))}")
    print(f"Jarak suara lain: {', '.join(f'{d:.2f}' for d in sorted(others))}")
    print(f"Ambang dipakai  : {threshold:.2f}")
    if others and max(owner) >= min(others):
        print("Peringatan: suaramu dan suara lain mirip; Emma mungkin sesekali menanggapi suara lain.")
    path = ROOT / VOICEPRINT_FILE
    path.write_text(json.dumps({"vector": center, "threshold": threshold, "owner": owner, "others": others}))
    print(f"Sidik suara disimpan di {path}")


if __name__ == "__main__":
    main()
