import numpy as np

from jarvis.audio_utils import RingBuffer, is_speech


def test_ring_buffer_keeps_newest_bytes():
    rb = RingBuffer(max_bytes=4)
    rb.push(b"ab")
    rb.push(b"cd")
    rb.push(b"ef")
    assert rb.drain() == b"cdef"
    assert rb.drain() == b""


def test_ring_buffer_chunk_larger_than_capacity():
    rb = RingBuffer(max_bytes=3)
    rb.push(b"abcdef")
    assert rb.drain() == b"def"


def test_is_speech_silence_false():
    assert is_speech(np.zeros(1280, dtype=np.int16).tobytes()) is False


def test_is_speech_loud_true():
    assert is_speech((np.ones(1280, dtype=np.int16) * 3000).tobytes()) is True


def test_is_speech_max_amplitude_no_overflow():
    assert is_speech((np.ones(1280, dtype=np.int16) * -32768).tobytes()) is True


def test_is_speech_empty_chunk_false():
    assert is_speech(b"") is False


def tone(level: int) -> bytes:
    return np.full(1280, level, dtype=np.int16).tobytes()  # RMS = level


def test_adaptive_vad_hears_quiet_speech_in_quiet_room():
    from jarvis.audio_utils import AdaptiveVAD

    vad = AdaptiveVAD(min_rms=120)
    for _ in range(20):
        assert not vad.is_speech(tone(20))
    assert vad.is_speech(tone(250))  # bicara pelan tengah malam


def test_adaptive_vad_ignores_sounds_below_minimum():
    from jarvis.audio_utils import AdaptiveVAD

    vad = AdaptiveVAD(min_rms=120)
    for _ in range(20):
        vad.is_speech(tone(5))
    assert not vad.is_speech(tone(100))


def test_adaptive_vad_adapts_to_noisy_room():
    from jarvis.audio_utils import AdaptiveVAD

    vad = AdaptiveVAD(min_rms=120)
    for _ in range(300):
        vad.is_speech(tone(100))  # kipas angin terus menyala
    assert not vad.is_speech(tone(200))
    assert vad.is_speech(tone(600))


def test_adaptive_vad_keeps_soft_syllables_right_after_speech():
    from jarvis.audio_utils import AdaptiveVAD

    vad = AdaptiveVAD(min_rms=120)
    for _ in range(20):
        vad.is_speech(tone(20))
    assert not vad.is_speech(tone(90))  # tanpa ucapan sebelumnya: belum dianggap bicara
    assert vad.is_speech(tone(250))
    assert vad.is_speech(tone(90))  # ujung kata yang pelan tetap dihitung
    for _ in range(10):
        vad.is_speech(tone(20))
    assert not vad.is_speech(tone(90))  # setelah jeda panjang, ambang normal lagi


def test_adaptive_vad_loud_speech_still_counts():
    from jarvis.audio_utils import AdaptiveVAD

    vad = AdaptiveVAD(min_rms=120)
    assert vad.is_speech(tone(8000))


def test_normalize_boosts_quiet_audio_up_to_max_gain():
    from jarvis.audio_utils import normalize_pcm

    out = np.frombuffer(normalize_pcm(tone(300), max_gain=10.0), dtype=np.int16)
    assert int(out.max()) == 3000


def test_normalize_does_not_reduce_or_clip_loud_audio():
    from jarvis.audio_utils import normalize_pcm

    assert normalize_pcm(tone(30000)) == tone(30000)


def test_normalize_keeps_silence_silent():
    from jarvis.audio_utils import normalize_pcm

    assert normalize_pcm(tone(0)) == tone(0)
