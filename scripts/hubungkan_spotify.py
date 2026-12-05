"""Hubungkan Jarvis ke akun Spotify-mu (sekali saja).

Jalankan:  python scripts/hubungkan_spotify.py
Browser akan terbuka untuk meminta izin; klik Agree. Token disimpan di .spotify_cache (tidak ikut git).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jarvis.config import ConfigError, load_config  # noqa: E402
from jarvis.spotify import make_client  # noqa: E402


def main() -> int:
    import os

    os.chdir(ROOT)
    try:
        cfg = load_config()
    except ConfigError as e:
        print(f"GAGAL: {e}")
        return 1
    if not cfg.spotify_client_id:
        print("GAGAL: SPOTIFY_CLIENT_ID belum diisi di .env")
        return 1
    sp = make_client(cfg.spotify_client_id)
    me = sp.current_user()
    devices = sp.devices().get("devices", [])
    print(f"OK: terhubung sebagai {me.get('display_name') or me.get('id')}, produk: {me.get('product', '?')}")
    print("Perangkat Spotify aktif: " + (", ".join(d["name"] for d in devices) or "(belum ada, buka aplikasi Spotify)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
