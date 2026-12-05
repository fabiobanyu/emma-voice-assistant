from jarvis.ducking import Ducker, Session


class FakeSessions:
    def __init__(self, sessions):
        self.s = {x.key: x for x in sessions}

    def list(self):
        return list(self.s.values())

    def set_volume(self, key, volume):
        old = self.s[key]
        self.s[key] = Session(old.key, old.pid, volume, old.peak)

    def vol(self, key):
        return round(self.s[key].volume, 3)


def setup():
    return FakeSessions([
        Session(("brave",), 10, 0.8, 0.2),  # YouTube berbunyi
        Session(("spotify",), 11, 0.6, 0.0),  # dijeda
        Session(("emma",), 99, 1.0, 0.3),  # suara Emma sendiri
        Session(("sistem",), 0, 1.0, 0.1),
    ])


def test_duck_lowers_only_other_playing_apps_and_restores():
    fs = setup()
    d = Ducker(fs, factor=0.25, own_pid=99)
    assert d.duck() == 1
    assert fs.vol(("brave",)) == 0.2
    assert fs.vol(("spotify",)) == 0.6 and fs.vol(("emma",)) == 1.0 and fs.vol(("sistem",)) == 1.0
    assert d.duck() == 0  # tidak dikecilkan dua kali
    d.restore()
    assert fs.vol(("brave",)) == 0.8


def test_restore_keeps_volume_changed_meanwhile():
    fs = setup()
    d = Ducker(fs, factor=0.25, own_pid=99)
    d.duck()
    fs.set_volume(("brave",), 0.5)  # pengguna/alat mengubah volume di tengah jalan
    d.restore()
    assert fs.vol(("brave",)) == 0.5


def test_others_playing_ignores_own_and_system_sound():
    assert Ducker(setup(), own_pid=99).others_playing() is True
    quiet = FakeSessions([Session(("emma",), 99, 1.0, 0.5), Session(("brave",), 10, 0.8, 0.0)])
    assert Ducker(quiet, own_pid=99).others_playing() is False
