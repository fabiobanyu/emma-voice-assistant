import numpy as np

from jarvis.overlay.state import OverlayState, covers_monitor, level_from_pcm
from jarvis.states import State


def test_state_names_for_js():
    s = OverlayState()
    assert s.snapshot()["state"] == "idle"
    s.on_state(State.LISTENING)
    assert s.snapshot()["state"] == "listening"
    s.on_state(State.SPEAKING)
    assert s.snapshot()["state"] == "speaking"


def test_level_zero_for_silence_and_one_for_loud():
    assert level_from_pcm(np.zeros(1280, dtype=np.int16).tobytes()) == 0.0
    loud = (np.ones(1280, dtype=np.int16) * 20000).tobytes()
    assert level_from_pcm(loud) == 1.0


def test_level_is_monotonic():
    quiet = level_from_pcm((np.ones(1280, dtype=np.int16) * 300).tobytes())
    mid = level_from_pcm((np.ones(1280, dtype=np.int16) * 3000).tobytes())
    assert 0.0 < quiet < mid < 1.0


def test_mic_level_only_reported_while_listening():
    s = OverlayState()
    loud = (np.ones(1280, dtype=np.int16) * 20000).tobytes()
    s.on_mic_chunk(loud)
    assert s.snapshot()["level"] == 0.0
    s.on_state(State.LISTENING)
    s.on_mic_chunk(loud)
    assert s.snapshot()["level"] == 1.0


def test_caption_kept_until_state_returns_idle():
    s = OverlayState()
    s.on_state(State.SPEAKING)
    s.set_caption("Opening Discord")
    assert s.snapshot()["caption"] == "Opening Discord"
    s.on_state(State.IDLE)
    assert s.snapshot()["caption"] == ""


def test_covers_monitor():
    mon = (0, 0, 1920, 1080)
    assert covers_monitor((0, 0, 1920, 1080), mon) is True
    assert covers_monitor((-8, -8, 1928, 1088), mon) is True
    assert covers_monitor((0, 0, 1920, 1040), mon) is False
    assert covers_monitor((100, 100, 800, 600), mon) is False


def test_hide_whenever_fullscreen_app():
    from jarvis.overlay.state import should_hide

    assert should_hide(fullscreen_app=True, state="idle") is True
    assert should_hide(fullscreen_app=True, state="listening") is True
    assert should_hide(fullscreen_app=False, state="idle") is False


def test_sleeping_state_name():
    s = OverlayState()
    s.on_state(State.SLEEPING)
    assert s.snapshot()["state"] == "sleeping"


def test_target_fps_smooth_while_thinking_and_speaking():
    from jarvis.overlay.state import target_fps

    assert target_fps("thinking", 0.0) == 60
    assert target_fps("speaking", 0.0) == 60
    assert target_fps("listening", 0.5) == 30
    assert target_fps("idle", 0.0) == 12
    assert target_fps("idle", 0.5) == 30  # orb masih meredup
