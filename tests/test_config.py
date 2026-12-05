import pytest

from jarvis.config import ConfigError, load_config


def test_load_config_reads_values():
    cfg = load_config({"GEMINI_API_KEY": "abc", "WAKE_THRESHOLD": "0.6"})
    assert cfg.api_key == "abc"
    assert cfg.wake_threshold == 0.6
    assert cfg.model == "gemini-3.6-flash"
    assert cfg.speech_rms == 120.0
    assert cfg.silence_timeout_s == 8.0


def test_missing_api_key_raises_with_env_hint():
    with pytest.raises(ConfigError, match=r"\.env"):
        load_config({})


def test_blank_api_key_raises():
    with pytest.raises(ConfigError):
        load_config({"GEMINI_API_KEY": "   "})


def test_bad_number_raises():
    with pytest.raises(ConfigError, match="WAKE_THRESHOLD"):
        load_config({"GEMINI_API_KEY": "abc", "WAKE_THRESHOLD": "tinggi"})


def test_speech_rms_configurable():
    cfg = load_config({"GEMINI_API_KEY": "abc", "SPEECH_RMS": "250"})
    assert cfg.speech_rms == 250.0


def test_old_live_model_key_is_ignored():
    cfg = load_config({"GEMINI_API_KEY": "abc", "GEMINI_LIVE_MODEL": "gemini-3.8-live"})
    assert cfg.model == "gemini-3.6-flash"


def test_tts_voice_and_language_defaults():
    cfg = load_config({"GEMINI_API_KEY": "abc"})
    assert cfg.tts_voice == "af_heart"
    assert cfg.end_silence_s == 1.5
    assert cfg.reply_language == "English"


def test_spotify_client_id_optional():
    assert load_config({"GEMINI_API_KEY": "abc"}).spotify_client_id == ""
    assert load_config({"GEMINI_API_KEY": "abc", "SPOTIFY_CLIENT_ID": " xyz "}).spotify_client_id == "xyz"


def test_overlay_flag():
    assert load_config({"GEMINI_API_KEY": "abc"}).overlay is True
    assert load_config({"GEMINI_API_KEY": "abc", "OVERLAY": "0"}).overlay is False
    assert load_config({"GEMINI_API_KEY": "abc", "OVERLAY": "false"}).overlay is False


def test_assistant_name_defaults_to_emma_and_is_configurable():
    assert load_config({"GEMINI_API_KEY": "abc"}).assistant_name == "Emma"
    assert load_config({"GEMINI_API_KEY": "abc", "ASSISTANT_NAME": "Jarvis"}).assistant_name == "Jarvis"


def test_home_city_configurable_with_neutral_default():
    assert load_config({"GEMINI_API_KEY": "abc"}).home_city == "Jakarta"
    assert load_config({"GEMINI_API_KEY": "abc", "HOME_CITY": "Surabaya"}).home_city == "Surabaya"
