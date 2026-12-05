"""Text-to-speech lokal (offline, CPU): Kokoro (natural, ceria) atau Piper (cadangan)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import numpy as np

MODELS_DIR = Path(__file__).resolve().parent.parent / "models"
KOKORO_MODEL = "kokoro-v1.0.fp16.onnx"
KOKORO_VOICES = "voices-v1.0.bin"
PIPER_FALLBACK = "en_GB-alan-medium"


def model_path_for(voice_name: str, models_dir: Path = MODELS_DIR) -> Path:
    return Path(models_dir) / f"{voice_name}.onnx"


class PiperTTS:
    def __init__(self, model_path: Path | None = None, voice: object | None = None) -> None:
        if voice is None:
            path = Path(model_path) if model_path is not None else model_path_for(PIPER_FALLBACK)
            if not path.exists():
                raise FileNotFoundError(
                    f"Model suara tidak ditemukan: {path}. Unduh dengan: "
                    f"python -m piper.download_voices {path.stem} --data-dir models"
                )
            from piper import PiperVoice

            voice = PiperVoice.load(str(path))
        self._voice = voice
        self.sample_rate: int = voice.config.sample_rate

    def synthesize(self, text: str) -> tuple[bytes, int]:
        """Ubah teks jadi PCM int16 mono. Kembalikan (pcm, sample_rate)."""
        if not text.strip():
            return b"", self.sample_rate
        pcm = b"".join(chunk.audio_int16_bytes for chunk in self._voice.synthesize(text))
        return pcm, self.sample_rate


class _FloatSpeedSession:
    """Membungkus sesi ONNX: model Kokoro rilis v1.1 meminta speed float, kokoro-onnx 0.4.x mengirim int32."""

    def __init__(self, sess) -> None:
        self._sess = sess

    def get_inputs(self):
        return self._sess.get_inputs()

    def run(self, output_names, inputs, *args, **kwargs):
        if "speed" in inputs:
            inputs = {**inputs, "speed": np.asarray(inputs["speed"], dtype=np.float32)}
        return self._sess.run(output_names, inputs, *args, **kwargs)


def fix_speed_dtype(kokoro) -> None:
    sess = getattr(kokoro, "sess", None)
    if sess is None:
        return
    for inp in sess.get_inputs():
        if inp.name == "speed" and inp.type == "tensor(float)":
            kokoro.sess = _FloatSpeedSession(sess)
            return


class KokoroTTS:
    sample_rate = 24000

    def __init__(
        self,
        model_path: Path | None = None,
        voices_path: Path | None = None,
        voice: str = "af_heart",
        speed: float = 1.05,
        kokoro: object | None = None,
    ) -> None:
        if kokoro is None:
            import onnxruntime
            from kokoro_onnx import Kokoro

            onnxruntime.set_default_logger_severity(3)  # sembunyikan peringatan ONNX yang tidak berbahaya
            opts = onnxruntime.SessionOptions()
            opts.enable_mem_pattern = False  # hemat ~130 MB RAM, kecepatan praktis sama (diukur 1,77 vs 1,79 s)
            sess = onnxruntime.InferenceSession(str(model_path), sess_options=opts, providers=["CPUExecutionProvider"])
            kokoro = Kokoro.from_session(sess, str(voices_path))
            fix_speed_dtype(kokoro)
        self._kokoro = kokoro
        self._voice = voice
        self._speed = speed
        self._lang = "en-gb" if voice.startswith(("bf_", "bm_")) else "en-us"

    def synthesize(self, text: str) -> tuple[bytes, int]:
        if not text.strip():
            return b"", self.sample_rate
        samples, rate = self._kokoro.create(text, voice=self._voice, speed=self._speed, lang=self._lang)
        pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype(np.int16).tobytes()
        return pcm, rate


def make_tts(
    voice_name: str,
    models_dir: Path = MODELS_DIR,
    piper: Callable[[Path], object] | None = PiperTTS,
    kokoro: Callable[..., object] | None = None,
):
    """Pilih mesin suara dari nama: nama Piper (mis. en_GB-alan-medium) atau nama Kokoro (mis. af_heart)."""
    models_dir = Path(models_dir)
    piper_path = model_path_for(voice_name, models_dir)
    if piper_path.exists():
        return piper(piper_path)

    k_model, k_voices = models_dir / KOKORO_MODEL, models_dir / KOKORO_VOICES
    if k_model.exists() and k_voices.exists():
        if kokoro is None:
            return KokoroTTS(k_model, k_voices, voice=voice_name)
        return kokoro(k_model, k_voices, voice=voice_name)

    print(f"Model Kokoro tidak ditemukan di {models_dir}; memakai suara cadangan {PIPER_FALLBACK}.")
    return piper(model_path_for(PIPER_FALLBACK, models_dir))


class PhraseCache:
    """Kalimat tetap (mis. "I'm back!") disusun sekali saat menyala, lalu diputar seketika tanpa menunggu TTS."""

    def __init__(self, tts) -> None:
        self._tts = tts
        self._cache: dict[str, tuple[bytes, int]] = {}
        self.sample_rate = tts.sample_rate

    def warm(self, sentences) -> None:
        for s in sentences:
            if s and s not in self._cache:
                self._cache[s] = self._tts.synthesize(s)

    def synthesize(self, text: str) -> tuple[bytes, int]:
        hit = self._cache.get(text)
        return hit if hit is not None else self._tts.synthesize(text)
