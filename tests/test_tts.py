from types import SimpleNamespace

import numpy as np

from jarvis.tts import PiperTTS


class FakeVoice:
    config = SimpleNamespace(sample_rate=22050)

    def synthesize(self, text):
        for word in text.split():
            yield SimpleNamespace(sample_rate=22050, audio_int16_bytes=word.encode())


def test_synthesize_joins_chunks_and_reports_rate():
    tts = PiperTTS(voice=FakeVoice())
    pcm, rate = tts.synthesize("halo fabio")
    assert pcm == b"halofabio"
    assert rate == 22050
    assert tts.sample_rate == 22050


def test_empty_text_gives_silence():
    tts = PiperTTS(voice=FakeVoice())
    pcm, rate = tts.synthesize("   ")
    assert pcm == b"" and rate == 22050


def test_missing_model_file_raises_with_download_hint(tmp_path):
    import pytest

    with pytest.raises(FileNotFoundError, match="download_voices en_GB-alan-medium"):
        PiperTTS(model_path=tmp_path / "en_GB-alan-medium.onnx")


def test_model_path_for_voice_name():
    from jarvis.tts import model_path_for

    assert model_path_for("en_GB-alan-medium").name == "en_GB-alan-medium.onnx"


class FakeKokoro:
    def __init__(self):
        self.calls = []

    def create(self, text, voice, speed=1.0, lang="en-us"):
        self.calls.append((text, voice, speed, lang))
        return np.array([0.0, 0.5, -1.0], dtype=np.float32), 24000


def test_kokoro_converts_float_to_int16():
    from jarvis.tts import KokoroTTS

    k = FakeKokoro()
    tts = KokoroTTS(voice="af_heart", kokoro=k)
    pcm, rate = tts.synthesize("Hi there!")
    assert rate == 24000 and tts.sample_rate == 24000
    assert np.frombuffer(pcm, dtype=np.int16).tolist() == [0, 16383, -32767]
    assert k.calls == [("Hi there!", "af_heart", 1.05, "en-us")]


def test_kokoro_british_voice_uses_en_gb():
    from jarvis.tts import KokoroTTS

    k = FakeKokoro()
    KokoroTTS(voice="bm_george", kokoro=k).synthesize("Cheers")
    assert k.calls[0][3] == "en-gb"


def test_make_tts_picks_piper_for_piper_voice(tmp_path):
    from jarvis.tts import make_tts

    (tmp_path / "en_GB-alan-medium.onnx").write_bytes(b"x")
    made = []
    make_tts("en_GB-alan-medium", models_dir=tmp_path, piper=lambda p: made.append(("piper", p.name)), kokoro=None)
    assert made == [("piper", "en_GB-alan-medium.onnx")]


def test_make_tts_picks_kokoro_when_files_exist(tmp_path):
    from jarvis.tts import make_tts

    (tmp_path / "kokoro-v1.0.fp16.onnx").write_bytes(b"x")
    (tmp_path / "voices-v1.0.bin").write_bytes(b"x")
    made = []
    make_tts("af_heart", models_dir=tmp_path, piper=None, kokoro=lambda m, v, voice: made.append(voice))
    assert made == ["af_heart"]


def test_make_tts_kokoro_missing_falls_back_to_piper(tmp_path, capsys):
    from jarvis.tts import make_tts

    (tmp_path / "en_GB-alan-medium.onnx").write_bytes(b"x")
    made = []
    make_tts("af_heart", models_dir=tmp_path, piper=lambda p: made.append(p.name), kokoro=None)
    assert made == ["en_GB-alan-medium.onnx"]
    assert "Kokoro" in capsys.readouterr().out


def test_speed_dtype_fixed_for_float_speed_models():
    from types import SimpleNamespace

    from jarvis.tts import fix_speed_dtype

    seen = {}

    class Sess:
        def get_inputs(self):
            return [SimpleNamespace(name="input_ids", type="tensor(int64)"), SimpleNamespace(name="speed", type="tensor(float)")]

        def run(self, names, inputs):
            seen.update(inputs)
            return ["ok"]

    k = SimpleNamespace(sess=Sess())
    fix_speed_dtype(k)
    assert k.sess.run(None, {"speed": np.array([1], dtype=np.int32)}) == ["ok"]
    assert seen["speed"].dtype == np.float32
    assert [i.name for i in k.sess.get_inputs()] == ["input_ids", "speed"]


def test_speed_dtype_untouched_for_int_speed_models():
    from types import SimpleNamespace

    from jarvis.tts import fix_speed_dtype

    sess = SimpleNamespace(get_inputs=lambda: [SimpleNamespace(name="speed", type="tensor(int32)")])
    k = SimpleNamespace(sess=sess)
    fix_speed_dtype(k)
    assert k.sess is sess
