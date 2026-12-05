"""YouTube tanpa API key: video teratas dari pencarian, dan live / video terbaru sebuah channel.

Membaca halaman publik YouTube (seperti browser) dari PC pengguna. Bila halaman tak terbaca,
kembali ke halaman pencarian biasa supaya pengguna tetap mendapat sesuatu.
"""

from __future__ import annotations

import json
import re
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import quote_plus

import math

from jarvis.matching import match_score, words

BASE = "https://www.youtube.com"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
    "Cookie": "CONSENT=YES+1",
}
CHANNEL_FILTER = "EgIQAg%253D%253D"  # filter pencarian: hanya channel

_VIDEO = re.compile(r'"videoRenderer":\{"videoId":"([\w-]{11})"')
_CHANNEL = re.compile(r'"channelRenderer":\{"channelId":"(UC[\w-]{22})"')
_CANONICAL = re.compile(r'<link rel="canonical" href="https://www\.youtube\.com/watch\?v=([\w-]{11})"')
_RSS_VIDEO = re.compile(r"<yt:videoId>([\w-]{11})</yt:videoId>")


def _fetch(url: str) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=8) as r:
        return r.read().decode("utf-8", "replace")


def watch_url(video_id: str) -> str:
    return f"{BASE}/watch?v={video_id}"


UNWANTED_WORDS = ("karaoke", "cover", "remix", "slowed", "sped", "8d", "reverb", "nightcore", "instrumental")
LONG_WORDS = ("playlist", "full", "album", "compilation", "kompilasi", "mix", "nonstop", "jam", "hour", "live", "podcast")


@dataclass(frozen=True)
class Video:
    video_id: str
    title: str = ""
    channel: str = ""
    length: str = ""  # kosong = siaran langsung / tidak diketahui
    views: str = ""

    def line(self) -> str:
        return f"{self.title} | {self.channel} | {self.length or 'LIVE'} | {self.views} | id={self.video_id}"

    def view_count(self) -> int:
        digits = re.sub(r"\D", "", self.views.split(" ")[0]) if self.views else ""
        return int(digits) if digits else 0

    def minutes(self) -> float:
        parts = [int(x) for x in self.length.split(":") if x.isdigit()]
        total = 0
        for x in parts:
            total = total * 60 + x
        return total / 60


def _text(node: dict) -> str:
    if "simpleText" in node:
        return node["simpleText"]
    return "".join(r.get("text", "") for r in node.get("runs", []))


def parse_results(html: str) -> list[Video]:
    """Video dari ytInitialData halaman pencarian (iklan & shorts terlewati)."""
    marker = "ytInitialData = "
    i = html.find(marker)
    if i < 0:
        return [Video(v) for v in _VIDEO.findall(html)]
    try:
        data, _ = json.JSONDecoder().raw_decode(html[i + len(marker) :])
    except ValueError:
        return [Video(v) for v in _VIDEO.findall(html)]
    found: list[Video] = []

    def walk(node: object) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "videoRenderer" and isinstance(value, dict) and "videoId" in value:
                    found.append(Video(
                        value["videoId"],
                        _text(value.get("title", {})),
                        _text(value.get("ownerText", {})),
                        _text(value.get("lengthText", {})),
                        _text(value.get("viewCountText", {})),
                    ))
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data)
    return found


class YouTube:
    def __init__(self, fetch: Callable[[str], str] = _fetch) -> None:
        self._fetch = fetch

    def _get(self, url: str) -> str:
        try:
            return self._fetch(url)
        except Exception:  # offline, diblokir, timeout: dianggap halaman kosong
            return ""

    def search(self, query: str, limit: int = 6) -> list[Video]:
        return parse_results(self._get(f"{BASE}/results?search_query={quote_plus(query)}"))[:limit]

    def video_for(self, query: str) -> str:
        """URL video yang paling cocok dengan kueri, atau halaman hasil pencarian bila gagal.

        Cocok = kata kueri ada di judul/channel; video > 15 menit (kompilasi) diturunkan kecuali kueri
        meminta playlist/full/mix/live; karaoke/cover/remix diturunkan kecuali diminta; bila seri, utamakan
        video resmi, channel artisnya, dan yang lebih banyak ditonton (tidak bergantung urutan YouTube).
        """
        videos = self.search(query, limit=8)
        if not videos:
            return f"{BASE}/results?search_query={quote_plus(query)}"
        wants_long = any(w in query.lower().split() for w in LONG_WORDS)

        asked = set(words(query))

        def score(v: Video) -> float:
            s = match_score(query, f"{v.title} {v.channel}")
            if not wants_long and v.minutes() > 15:
                s -= 0.5
            title = set(words(v.title))
            s -= 0.3 * sum(1 for w in UNWANTED_WORDS if w in title and w not in asked)  # karaoke/cover tak diminta
            if title & {"official", "resmi"}:
                s += 0.05
            if asked & set(words(v.channel)):  # channel milik artisnya sendiri
                s += 0.05
            return s + min(0.03, math.log10(v.view_count() + 1) / 250)  # sedikit utamakan yang populer

        best = max(enumerate(videos), key=lambda p: (score(p[1]), -p[0]))[1]
        return watch_url(best.video_id)

    def channel_video(self, name: str, prefer_live: bool = True) -> tuple[str, str]:
        """(url, jenis): jenis = live | latest | channel | search."""
        m = _CHANNEL.search(self._get(f"{BASE}/results?sp={CHANNEL_FILTER}&search_query={quote_plus(name)}"))
        if not m:
            return f"{BASE}/results?search_query={quote_plus(name)}", "search"
        cid = m.group(1)
        if prefer_live:
            page = self._get(f"{BASE}/channel/{cid}/live")
            live = _CANONICAL.search(page)
            if '"isLiveNow":true' in page and live:
                return watch_url(live.group(1)), "live"
        latest = _RSS_VIDEO.search(self._get(f"{BASE}/feeds/videos.xml?channel_id={cid}"))
        if latest:
            return watch_url(latest.group(1)), "latest"
        return f"{BASE}/channel/{cid}/videos", "channel"
