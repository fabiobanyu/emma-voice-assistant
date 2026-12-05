"""Cek manual: apakah API key dan model Gemini bisa dipakai (free tier).

Jalankan dari folder proyek:  python scripts/cek_gemini.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jarvis.config import ConfigError, load_config  # noqa: E402


def main() -> int:
    try:
        cfg = load_config()
    except ConfigError as e:
        print(f"GAGAL: {e}")
        return 1
    from google import genai

    client = genai.Client(api_key=cfg.api_key)
    t = time.time()
    try:
        r = client.models.generate_content(model=cfg.model, contents="Reply with one word: ready.")
    except Exception as e:  # noqa: BLE001 - laporan satu baris untuk pengguna
        print(f"GAGAL: model {cfg.model} tidak bisa dipakai: {str(e)[:200]}")
        return 1
    print(f"OK: model {cfg.model} menjawab {r.text.strip()!r} dalam {time.time() - t:.2f} detik")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
