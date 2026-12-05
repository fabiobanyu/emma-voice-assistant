import pytest

from jarvis.spotify import SpotifyError, SpotifyPlayer


class FakeSp:
    def __init__(self, devices_seq=None, items=None):
        self.devices_seq = list(devices_seq or [[{"id": "pc", "type": "Computer", "is_active": True}]])
        self.items = items if items is not None else [{"uri": "spotify:track:1", "name": "Rumah ke Rumah", "artists": [{"name": "Hindia"}]}]
        self.played = []
        self.searches = []

    def search(self, q, limit, type):
        self.searches.append((q, type))
        return {type + "s": {"items": self.items}}

    def devices(self):
        seq = self.devices_seq
        return {"devices": seq.pop(0) if len(seq) > 1 else seq[0]}

    def start_playback(self, device_id=None, uris=None, context_uri=None):
        self.played.append((device_id, uris, context_uri))


def player(sp, launched=None):
    launched = launched if launched is not None else []
    return SpotifyPlayer(sp=sp, launch_app=lambda: launched.append(1), sleep=lambda s: None)


def test_plays_top_track_on_active_device():
    sp = FakeSp()
    title = player(sp).play("hindia rumah ke rumah")
    assert sp.played == [("pc", ["spotify:track:1"], None)]
    assert title == "Rumah ke Rumah by Hindia"


def test_playlist_uses_context_uri():
    sp = FakeSp(items=[{"uri": "spotify:playlist:9", "name": "Lofi Beats", "owner": {"display_name": "Spotify"}}])
    title = player(sp).play("lofi beats", kind="playlist")
    assert sp.searches == [("lofi beats", "playlist")]
    assert sp.played == [("pc", None, "spotify:playlist:9")]
    assert title == "Lofi Beats"


def test_opens_spotify_when_no_device_then_plays():
    sp = FakeSp(devices_seq=[[], [], [{"id": "pc", "type": "Computer", "is_active": False}]])
    launched = []
    player(sp, launched).play("hindia")
    assert launched == [1]
    assert sp.played[0][0] == "pc"


def test_prefers_computer_device_when_none_active():
    sp = FakeSp(devices_seq=[[{"id": "hp", "type": "Smartphone", "is_active": False}, {"id": "pc", "type": "Computer", "is_active": False}]])
    player(sp).play("hindia")
    assert sp.played[0][0] == "pc"


def test_no_results_raises():
    with pytest.raises(SpotifyError, match="tidak ditemukan|not found"):
        player(FakeSp(items=[])).play("asdfghjkl")


def test_no_device_after_waiting_raises():
    sp = FakeSp(devices_seq=[[]])
    with pytest.raises(SpotifyError):
        player(sp).play("hindia")


def track(uri, name, artist):
    return {"uri": uri, "name": name, "artists": [{"name": artist}]}


def test_play_picks_best_matching_track_not_just_first():
    sp = FakeSp(items=[
        track("spotify:track:x", "Diri", "Tulus"),
        track("spotify:track:ok", "Hati-Hati di Jalan", "Tulus"),
        track("spotify:track:y", "Fasih Merasa", "SIVIA"),
    ])
    title = player(sp).play("hati hati di jalan tulus")
    assert sp.played == [("pc", ["spotify:track:ok"], None)]
    assert title == "Hati-Hati di Jalan by Tulus"


def test_play_keeps_spotify_order_when_nothing_matches_better():
    sp = FakeSp(items=[track("spotify:track:1", "Rumah ke Rumah", "Hindia"), track("spotify:track:2", "Evaluasi", "Hindia")])
    player(sp).play("lagu sedih hindia yang terkenal")
    assert sp.played[0][1] == ["spotify:track:1"]


def test_search_lists_candidates_with_uri():
    sp = FakeSp(items=[track("spotify:track:a", "Sial", "Mahalini"), track("spotify:track:b", "Sisa Rasa", "Mahalini")])
    found = player(sp).search("sial mahalini", limit=5)
    assert sp.searches == [("sial mahalini", "track")]
    assert found == [("Sial by Mahalini", "spotify:track:a"), ("Sisa Rasa by Mahalini", "spotify:track:b")]


def test_play_uri_track_and_context():
    sp = FakeSp()
    p = player(sp)
    p.play_uri("spotify:track:abc")
    p.play_uri("spotify:album:xyz")
    assert sp.played == [("pc", ["spotify:track:abc"], None), ("pc", None, "spotify:album:xyz")]


def test_play_uri_rejects_non_spotify_uri():
    with pytest.raises(SpotifyError):
        player(FakeSp()).play_uri("https://evil.example")
