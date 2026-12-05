"""Diagnosa: struktur ytInitialData di halaman pencarian YouTube + saran ejaan."""

import json
import re
import sys
import urllib.parse
import urllib.request

H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
     "Accept-Language": "en-US,en;q=0.9", "Cookie": "CONSENT=YES+1"}
q = sys.argv[1] if len(sys.argv) > 1 else "tulus hati hati di jalan"
html = urllib.request.urlopen(urllib.request.Request("https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(q), headers=H), timeout=10).read().decode("utf-8", "replace")
i = html.index("ytInitialData = ") + len("ytInitialData = ")
data, _ = json.JSONDecoder().raw_decode(html[i:])
found = []


def walk(o):
    if isinstance(o, dict):
        for k, v in o.items():
            if k == "videoRenderer":
                found.append(v)
            else:
                walk(v)
    elif isinstance(o, list):
        for x in o:
            walk(x)


walk(data)
for v in found[:6]:
    print(v.get("videoId"), "|", v["title"]["runs"][0]["text"], "|", v.get("ownerText", {}).get("runs", [{}])[0].get("text"),
          "|", v.get("lengthText", {}).get("simpleText"), "|", v.get("viewCountText", {}).get("simpleText"),
          "| live" if any("LIVE" in json.dumps(b) for b in v.get("badges", [])) else "")
keys = set(re.findall(r'"(\w+Renderer|\w+ViewModel)":', html))
print("renderer lain:", sorted(k for k in keys if "reel" in k.lower() or "short" in k.lower() or "ad" in k.lower())[:10])
sug = urllib.request.urlopen(urllib.request.Request("https://suggestqueries.google.com/complete/search?client=firefox&ds=yt&q=" + urllib.parse.quote_plus("tulus hati hati dijalam"), headers=H), timeout=10).read().decode("utf-8", "replace")
print("saran ejaan:", sug[:200])
