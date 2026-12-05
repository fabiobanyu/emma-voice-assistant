import numpy as np

from jarvis.wakeword import WakeDetector
from tests.fakes import FakeClock, FakeModel

CHUNK = np.zeros(1280, dtype=np.int16).tobytes()


def test_triggers_above_threshold():
    det = WakeDetector(0.5, model=FakeModel([0.2, 0.7]), clock=FakeClock())
    assert det.process(CHUNK) is False
    assert det.process(CHUNK) is True


def test_cooldown_blocks_second_trigger():
    clock = FakeClock()
    det = WakeDetector(0.5, model=FakeModel([0.9, 0.9]), cooldown_s=2.0, clock=clock)
    assert det.process(CHUNK) is True
    clock.advance(1.0)
    assert det.process(CHUNK) is False


def test_triggers_again_after_cooldown():
    clock = FakeClock()
    det = WakeDetector(0.5, model=FakeModel([0.9, 0.9]), cooldown_s=2.0, clock=clock)
    det.process(CHUNK)
    clock.advance(2.1)
    assert det.process(CHUNK) is True


def test_threshold_is_inclusive():
    det = WakeDetector(0.5, model=FakeModel([0.5]), clock=FakeClock())
    assert det.process(CHUNK) is True


def test_reset_resets_model():
    model = FakeModel([])
    det = WakeDetector(0.5, model=model, clock=FakeClock())
    det.reset()
    assert model.reset_called is True


class FakeRecognizer:
    """Pengenal Vosk palsu: tiap AcceptWaveform mengeluarkan satu langkah skrip ("final:teks" atau "teks parsial")."""

    def __init__(self, script):
        self.script = list(script)
        self.current = ""
        self.final = False
        self.resets = 0

    def AcceptWaveform(self, data):
        step = self.script.pop(0) if self.script else ""
        self.final = step.startswith("final:")
        self.current = step.removeprefix("final:")
        return self.final

    def Result(self):
        import json

        words = []
        for token in self.current.split():  # "kata" atau "kata:keyakinan"
            word, _, conf = token.partition(":")
            words.append({"word": word, "conf": float(conf or 1.0)})
        return json.dumps({"text": " ".join(w["word"] for w in words), "result": words})

    def PartialResult(self):
        return '{"partial": "%s"}' % self.current

    def Reset(self):
        self.resets += 1


def test_name_wake_detector_ignores_partial_results():
    from jarvis.wakeword import NameWakeDetector

    rec = FakeRecognizer(["", "hey", "hey emma"])
    det = NameWakeDetector("Emma", recognizer=rec, clock=FakeClock())
    assert not any(det.process(CHUNK) for _ in range(3))  # parsial mudah tertipu suara YouTube


def test_name_wake_detector_triggers_on_confident_hey_name():
    from jarvis.wakeword import NameWakeDetector

    rec = FakeRecognizer(["", "final:hey emma:0.97 [unk]"])
    det = NameWakeDetector("Emma", recognizer=rec, clock=FakeClock())
    assert [det.process(CHUNK) for _ in range(2)] == [False, True]
    assert rec.resets == 1  # mulai bersih setelah terpicu


def test_name_wake_detector_needs_hey_and_confidence():
    from jarvis.wakeword import NameWakeDetector

    script = ["final:[unk] emma [unk]", "final:hey emma:0.6", "final:emma hey", "final:hey [unk] emma", "final:[unk] [unk]"]
    det = NameWakeDetector("Emma", recognizer=FakeRecognizer(script), clock=FakeClock())
    assert not any(det.process(CHUNK) for _ in range(len(script)))


def test_name_wake_detector_accepts_hi_hello_halo_okay():
    from jarvis.wakeword import NameWakeDetector

    clock = FakeClock()
    script = ["final:hi emma:0.95", "final:hello emma:0.9", "final:halo emma:0.9", "final:okay emma:0.88"]
    det = NameWakeDetector("Emma", recognizer=FakeRecognizer(script), clock=clock)
    results = []
    for _ in script:
        results.append(det.process(CHUNK))
        clock.advance(3.0)
    assert results == [True, True, True, True]


def test_name_alone_only_as_its_own_confident_utterance():
    from jarvis.wakeword import NameWakeDetector

    clock = FakeClock()
    det = NameWakeDetector("Emma", recognizer=FakeRecognizer(["final:emma:0.98"]), clock=clock)
    assert det.process(CHUNK) is True
    rejected = ["final:emma:0.9", "final:[unk] emma:0.99", "final:emma:0.99 [unk]", "final:oh emma:0.99"]
    det = NameWakeDetector("Emma", recognizer=FakeRecognizer(rejected), clock=clock)
    assert not any(det.process(CHUNK) for _ in rejected)


def test_name_wake_detector_cooldown():
    from jarvis.wakeword import NameWakeDetector

    clock = FakeClock()
    script = ["final:hey emma"] * 3
    det = NameWakeDetector("Emma", recognizer=FakeRecognizer(script), cooldown_s=2.0, clock=clock)
    assert det.process(CHUNK) is True
    clock.advance(1.0)
    assert det.process(CHUNK) is False
    clock.advance(1.5)
    assert det.process(CHUNK) is True


def test_name_wake_detector_reset_resets_recognizer():
    from jarvis.wakeword import NameWakeDetector

    rec = FakeRecognizer([])
    NameWakeDetector("Emma", recognizer=rec, clock=FakeClock()).reset()
    assert rec.resets == 1


def test_wake_grammar_contains_name_phrases():
    from jarvis.wakeword import wake_grammar

    grammar = wake_grammar("Emma")
    for phrase in ("hey emma", "hi emma", "hello emma", "halo emma", "okay emma", "emma"):
        assert phrase in grammar
    assert grammar[-1] == "[unk]"


class FakeFinalRec:
    """Pengenal palsu: potongan ke-n memberi hasil akhir dari skrip (None = belum ada hasil akhir)."""

    def __init__(self, finals):
        self.finals = list(finals)
        self.text = ""

    def AcceptWaveform(self, pcm):
        nxt = self.finals.pop(0) if self.finals else None
        if nxt is None:
            return False
        self.text = nxt
        return True

    def Result(self):
        import json

        return json.dumps({"text": self.text})

    def Reset(self):
        pass


def test_wake_phrase_matching_needs_whole_phrase():
    from jarvis.wakeword import is_wake_request

    assert is_wake_request("hey emma wake up")
    assert is_wake_request("hey emma bang gun [unk]")
    assert is_wake_request("mode normal")
    assert not is_wake_request("hey emma")
    assert not is_wake_request("hey emma [unk]")
    assert not is_wake_request("hey emma i [unk]")  # "ayo main lagi" pernah terbaca "i"


def test_wake_phrase_listener_uses_final_results_only():
    from jarvis.wakeword import WakePhraseListener

    lst = WakePhraseListener("Emma", recognizer=FakeFinalRec([None, "hey emma [unk]", None, "wake up"]))
    assert [lst.feed(b"x") for _ in range(4)] == [False, False, False, True]


def test_phrase_cache_serves_warmed_sentences_instantly():
    from jarvis.tts import PhraseCache

    class Slow:
        sample_rate = 24000

        def __init__(self):
            self.calls = []

        def synthesize(self, text):
            self.calls.append(text)
            return b"pcm-" + text.encode(), 24000

    slow = Slow()
    cache = PhraseCache(slow)
    cache.warm(["I'm back!"])
    assert cache.synthesize("I'm back!") == (b"pcm-I'm back!", 24000)
    cache.synthesize("other")
    assert slow.calls == ["I'm back!", "other"]
