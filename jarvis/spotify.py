"""Memutar lagu langsung di Spotify lewat Web API (butuh Premium; Premium Student bisa)."""

from __future__ import annotations

import time
from collections.abc import Callable

from jarvis.matching import match_score

SCOPE = "user-modify-playback-state user-read-playback-state"
REDIRECT_URI = "http://127.0.0.1:8888/callback"
KINDS = ("track", "artist", "album", "playlist")
WAIT_FOR_DEVICE_S = 12


class SpotifyError(Exception):
    """Lagu tidak bisa diputar (tidak ada hasil, perangkat tidak siap, atau API menolak)."""


def make_client(client_id: str, cache_path: str = ".spotify_cache"):
    import spotipy
    from spotipy.cache_handler import CacheFileHandler
    from spotipy.oauth2 import SpotifyPKCE

    auth = SpotifyPKCE(
        client_id=client_id,
        redirect_uri=REDIRECT_URI,
        scope=SCOPE,
        cache_handler=CacheFileHandler(cache_path=cache_path),
        open_browser=True,
    )
    return spotipy.Spotify(auth_manager=auth, requests_timeout=10)


class SpotifyPlayer:
    def __init__(
        self,
        sp,
        launch_app: Callable[[], None],
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._sp = sp
        self._launch_app = launch_app
        self._sleep = sleep

    def _device_id(self) -> str:
        devices = self._sp.devices().get("devices", [])
        if not devices:
            self._launch_app()
            waited = 0.0
            while not devices and waited < WAIT_FOR_DEVICE_S:
                self._sleep(1.0)
                waited += 1.0
                devices = self._sp.devices().get("devices", [])
        if not devices:
            raise SpotifyError("Spotify belum siap di perangkat mana pun")
        for d in devices:
            if d.get("is_active"):
                return d["id"]
        computers = [d for d in devices if d.get("type") == "Computer"]
        return (computers or devices)[0]["id"]

    def get_volume(self) -> int:
        """Volume perangkat Spotify yang sedang memutar (0..100)."""
        playback = self._sp.current_playback() or {}
        device = playback.get("device") or {}
        if device.get("volume_percent") is None:
            raise SpotifyError("Tidak ada perangkat Spotify yang aktif")
        return int(device["volume_percent"])

    def set_volume(self, level: int) -> None:
        self._sp.volume(int(max(0, min(100, level))))

    def _items(self, query: str, kind: str, limit: int) -> list[dict]:
        try:
            items = self._sp.search(q=query, limit=limit, type=kind).get(kind + "s", {}).get("items", [])
        except Exception as e:  # noqa: BLE001 - kesalahan jaringan/API
            raise SpotifyError(f"Pencarian Spotify gagal: {e}") from e
        return [i for i in items if i]

    def search(self, query: str, kind: str = "track", limit: int = 5) -> list[tuple[str, str]]:
        """Kandidat (judul tampilan, uri) untuk dipilih Gemini."""
        kind = kind if kind in KINDS else "track"
        return [(_label(i, kind), i["uri"]) for i in self._items(query, kind, limit)]

    def play(self, query: str, kind: str = "track") -> str:
        """Cari, pilih hasil yang paling cocok dengan kueri, lalu putar. Kembalikan judul yang diputar."""
        kind = kind if kind in KINDS else "track"
        items = self._items(query, kind, 8)
        if not items:
            raise SpotifyError(f"'{query}' tidak ditemukan di Spotify")
        ranked = sorted(enumerate(items), key=lambda p: (-match_score(query, _label(p[1], kind)), p[0]))
        item = ranked[0][1]
        self.play_uri(item["uri"])
        return _label(item, kind)

    def play_uri(self, uri: str) -> None:
        """Putar uri Spotify tertentu (lagu → uris, album/playlist/artis → context_uri)."""
        if not uri.startswith("spotify:"):
            raise SpotifyError(f"Bukan uri Spotify: {uri}")
        device = self._device_id()
        try:
            if uri.startswith("spotify:track:"):
                self._sp.start_playback(device_id=device, uris=[uri])
            else:
                self._sp.start_playback(device_id=device, context_uri=uri)
        except Exception as e:  # noqa: BLE001
            raise SpotifyError(f"Spotify menolak memutar: {e}") from e


def _label(item: dict, kind: str) -> str:
    if kind in ("track", "album") and item.get("artists"):
        return f"{item['name']} by {item['artists'][0]['name']}"
    return item["name"]
