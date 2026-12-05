"""Model Vosk dimuat sekali lalu dipakai bersama (wake word + sidik suara), hemat ~380 MB RAM."""

from __future__ import annotations

from functools import lru_cache


@lru_cache(maxsize=4)
def get_model(path: str):
    from vosk import Model, SetLogLevel

    SetLogLevel(-1)
    return Model(str(path))
