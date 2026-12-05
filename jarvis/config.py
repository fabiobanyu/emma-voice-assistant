"""Konfigurasi Jarvis dari file .env atau environment."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

DEFAULTS = {
    "GEMINI_MODEL": "gemini-3.6-flash",
    # Dipakai bergantian saat model utama kena batas kuota gratis (429).
    "GEMINI_FALLBACK_MODELS": "gemini-3.1-flash-lite,gemini-3.5-flash-lite",
    "WAKE_THRESHOLD": "0.5",
    "SILENCE_TIMEOUT_S": "8",
    "LOG_DIR": "logs",
    "SPEECH_RMS": "120",
    "TTS_VOICE": "af_heart",
    "END_SILENCE_S": "1.5",
    "REPLY_LANGUAGE": "English",
    "ASSISTANT_NAME": "Emma",
    "HOME_CITY": "Jakarta",
}


class ConfigError(Exception):
    """Konfigurasi tidak lengkap atau tidak valid."""


@dataclass(frozen=True)
class Config:
    api_key: str
    model: str
    wake_threshold: float
    silence_timeout_s: float
    log_dir: Path
    speech_rms: float = 120.0
    tts_voice: str = DEFAULTS["TTS_VOICE"]
    reply_language: str = DEFAULTS["REPLY_LANGUAGE"]
    end_silence_s: float = 1.5
    spotify_client_id: str = ""
    overlay: bool = True
    assistant_name: str = DEFAULTS["ASSISTANT_NAME"]
    home_city: str = DEFAULTS["HOME_CITY"]
    fallback_models: tuple[str, ...] = ()


def _number(env: Mapping[str, str], key: str) -> float:
    raw = env.get(key, DEFAULTS[key])
    try:
        return float(raw)
    except ValueError:
        raise ConfigError(
            f"{key} harus berupa angka, tetapi berisi '{raw}'. Periksa file .env."
        ) from None


def _text(env: Mapping[str, str], key: str) -> str:
    return (env.get(key) or DEFAULTS[key]).strip()


def load_config(env: Mapping[str, str] | None = None) -> Config:
    """Baca konfigurasi. env=None berarti baca .env lalu os.environ."""
    if env is None:
        from dotenv import load_dotenv

        load_dotenv()
        env = os.environ

    api_key = env.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise ConfigError(
            "GEMINI_API_KEY belum diisi. Salin .env.example menjadi .env, "
            "lalu isi API key dari Google AI Studio."
        )

    return Config(
        api_key=api_key,
        model=_text(env, "GEMINI_MODEL"),
        wake_threshold=_number(env, "WAKE_THRESHOLD"),
        silence_timeout_s=_number(env, "SILENCE_TIMEOUT_S"),
        log_dir=Path(env.get("LOG_DIR", DEFAULTS["LOG_DIR"])),
        speech_rms=_number(env, "SPEECH_RMS"),
        tts_voice=_text(env, "TTS_VOICE"),
        reply_language=_text(env, "REPLY_LANGUAGE"),
        end_silence_s=_number(env, "END_SILENCE_S"),
        spotify_client_id=env.get("SPOTIFY_CLIENT_ID", "").strip(),
        assistant_name=_text(env, "ASSISTANT_NAME"),
        home_city=_text(env, "HOME_CITY"),
        fallback_models=tuple(m.strip() for m in _text(env, "GEMINI_FALLBACK_MODELS").split(",") if m.strip()),
        overlay=env.get("OVERLAY", "1").strip().lower() not in ("0", "false", "no", "off"),
    )
