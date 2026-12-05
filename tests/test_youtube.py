from jarvis.youtube import YouTube

CID = "UCoIiiHof6BJ85PLuLkuxuhw"
SEARCH_CHANNEL = 'x"channelRenderer":{"channelId":"%s","title"' % CID
LIVE_NOW = '"isLiveNow":true <link rel="canonical" href="https://www.youtube.com/watch?v=LIVEvid0001">'
NOT_LIVE = '"isLiveNow":false <link rel="canonical" href="https://www.youtube.com/watch?v=OLDvid00001">'
RSS = "<feed><entry><yt:videoId>NEWvid00001</yt:videoId><title>Video baru</title></entry>" \
      "<entry><yt:videoId>OLDvid00002</yt:videoId></entry></feed>"
SEARCH_VIDEO = 'a"videoRenderer":{"videoId":"TOPvid00001","x" "videoRenderer":{"videoId":"SECvid00001"'


def fake_fetch(pages):
    calls = []

    def fetch(url):
        calls.append(url)
        for key, page in pages.items():
            if key in url:
                if isinstance(page, Exception):
                    raise page
                return page
        return ""

    fetch.calls = calls
    return fetch


def test_play_search_opens_top_video():
    yt = YouTube(fetch=fake_fetch({"results?search_query=lofi": SEARCH_VIDEO}))
    assert yt.video_for("lofi") == "https://www.youtube.com/watch?v=TOPvid00001"


def test_play_search_falls_back_to_results_page_when_offline():
    yt = YouTube(fetch=fake_fetch({"results": OSError("offline")}))
    assert yt.video_for("lofi hip hop") == "https://www.youtube.com/results?search_query=lofi+hip+hop"


def test_channel_live_now_plays_live_stream():
    yt = YouTube(fetch=fake_fetch({"sp=": SEARCH_CHANNEL, f"{CID}/live": LIVE_NOW, "feeds": RSS}))
    assert yt.channel_video("Windah Basudara") == ("https://www.youtube.com/watch?v=LIVEvid0001", "live")


def test_channel_not_live_plays_latest_upload():
    yt = YouTube(fetch=fake_fetch({"sp=": SEARCH_CHANNEL, f"{CID}/live": NOT_LIVE, "feeds": RSS}))
    assert yt.channel_video("Windah Basudara") == ("https://www.youtube.com/watch?v=NEWvid00001", "latest")


def test_channel_latest_mode_skips_live_check():
    fetch = fake_fetch({"sp=": SEARCH_CHANNEL, f"{CID}/live": LIVE_NOW, "feeds": RSS})
    url, kind = YouTube(fetch=fetch).channel_video("Windah", prefer_live=False)
    assert (url, kind) == ("https://www.youtube.com/watch?v=NEWvid00001", "latest")
    assert not any("/live" in u for u in fetch.calls)


def test_channel_not_found_opens_channel_search():
    yt = YouTube(fetch=fake_fetch({"sp=": "no channels here"}))
    url, kind = yt.channel_video("Windah Basudara")
    assert kind == "search"
    assert "search_query=Windah+Basudara" in url


def test_channel_without_rss_opens_channel_page():
    yt = YouTube(fetch=fake_fetch({"sp=": SEARCH_CHANNEL, f"{CID}/live": NOT_LIVE, "feeds": OSError("x")}))
    assert yt.channel_video("Windah") == (f"https://www.youtube.com/channel/{CID}/videos", "channel")


import json as _json


def page(videos):
    data = {"contents": {"sectionListRenderer": {"contents": [
        {"itemSectionRenderer": {"contents": [{"adSlotRenderer": {"x": 1}}] + [{"videoRenderer": v} for v in videos]}}
    ]}}}
    return "<script>var ytInitialData = " + _json.dumps(data) + ";</script>"


def vid(vid_id, title, channel, length="4:03", views="1,000 views", live=False):
    v = {"videoId": vid_id, "title": {"runs": [{"text": title}]}, "ownerText": {"runs": [{"text": channel}]},
         "viewCountText": {"simpleText": views}}
    if length:
        v["lengthText"] = {"simpleText": length}
    if live:
        v["badges"] = [{"metadataBadgeRenderer": {"label": "LIVE"}}]
    return v


RESULTS = page([
    vid("PLAYLIST001", "TULUS - PLAYLIST 11 LAGU TERBAIK | HATI-HATI DI JALAN", "Neima", "1:01:39"),
    vid("OFFICIAL001", "TULUS - Hati-Hati di Jalan (Official Music Video)", "Tulus", "4:22", "67,215,382 views"),
    vid("COVER000001", "Hati-Hati di Jalan cover akustik", "Random", "3:50"),
])


def test_search_parses_titles_channels_and_skips_ads():
    found = YouTube(fetch=fake_fetch({"results?search_query=": RESULTS})).search("tulus hati hati di jalan")
    assert [v.video_id for v in found] == ["PLAYLIST001", "OFFICIAL001", "COVER000001"]
    assert found[1].title == "TULUS - Hati-Hati di Jalan (Official Music Video)"
    assert found[1].channel == "Tulus" and found[1].length == "4:22"


def test_video_for_prefers_single_song_over_long_compilation():
    yt = YouTube(fetch=fake_fetch({"results?search_query=": RESULTS}))
    assert yt.video_for("tulus hati hati di jalan") == "https://www.youtube.com/watch?v=OFFICIAL001"


def test_video_for_allows_long_video_when_asked_for_playlist():
    yt = YouTube(fetch=fake_fetch({"results?search_query=": RESULTS}))
    assert yt.video_for("playlist lagu terbaik tulus") == "https://www.youtube.com/watch?v=PLAYLIST001"


def test_video_line_is_readable_for_gemini():
    found = YouTube(fetch=fake_fetch({"results?search_query=": RESULTS})).search("x")
    assert found[1].line() == "TULUS - Hati-Hati di Jalan (Official Music Video) | Tulus | 4:22 | 67,215,382 views | id=OFFICIAL001"


TIED = page([
    vid("KARAOKE0001", "Tulus – Hati-Hati di Jalan (Karaoke Version)", "Capleo Music", "4:18", "1,320,431 views"),
    vid("LIRIKFAN001", "Hati-Hati di Jalan - Tulus | Lirik Lagu", "Indolirik", "4:03", "801,290 views"),
    vid("OFFICIAL001", "TULUS - Hati-Hati di Jalan (Official Music Video)", "Tulus", "4:22", "67,215,509 views"),
    vid("COVERVID001", "Hati-Hati di Jalan - Tulus (Cover)", "Someone", "3:50", "9,000,000 views"),
])


def test_ties_prefer_official_artist_video_regardless_of_youtube_order():
    yt = YouTube(fetch=fake_fetch({"results?search_query=": TIED}))
    assert yt.video_for("tulus hati hati di jalan") == "https://www.youtube.com/watch?v=OFFICIAL001"


def test_karaoke_or_cover_allowed_when_asked():
    yt = YouTube(fetch=fake_fetch({"results?search_query=": TIED}))
    assert yt.video_for("tulus hati hati di jalan karaoke") == "https://www.youtube.com/watch?v=KARAOKE0001"


def test_view_count_parsing():
    from jarvis.youtube import Video

    assert Video("x", views="67,215,509 views").view_count() == 67215509
    assert Video("x", views="59,715 watching").view_count() == 59715
    assert Video("x", views="").view_count() == 0
