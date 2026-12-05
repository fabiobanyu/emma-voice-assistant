"""Diagnosa: bisakah halaman YouTube dibaca tanpa API key (pencarian channel, status live, RSS)."""

import re
import sys
import urllib.parse
import urllib.request

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
           "Chrome/131.0 Safari/537.36", "Accept-Language": "en-US,en;q=0.9", "Cookie": "CONSENT=YES+1"}


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=10).read().decode("utf-8", "replace")


name = sys.argv[1] if len(sys.argv) > 1 else "Windah Basudara"
html = get("https://www.youtube.com/results?sp=EgIQAg%253D%253D&search_query=" + urllib.parse.quote_plus(name))
m = re.search(r'"channelRenderer":\{"channelId":"(UC[\w-]{22})"', html)
print("channelRenderer:", m and m.group(1), "| semua channelId pertama:", re.findall(r'"channelId":"(UC[\w-]{22})"', html)[:3])
cid = m.group(1)
live = get(f"https://www.youtube.com/channel/{cid}/live")
print("isLiveNow true:", '"isLiveNow":true' in live, "| canonical:", re.findall(r'<link rel="canonical" href="([^"]+)"', live)[:1])
rss = get(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}")
print("RSS video terbaru:", re.findall(r"<yt:videoId>([\w-]{11})</yt:videoId>", rss)[:2], re.findall(r"<title>([^<]+)</title>", rss)[1:3])
v = get("https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus("lofi hip hop"))
print("video teratas pencarian:", re.findall(r'"videoRenderer":\{"videoId":"([\w-]{11})"', v)[:2])
