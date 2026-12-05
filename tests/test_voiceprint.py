import json

import numpy as np

from jarvis.voiceprint import VoicePrint, choose_threshold, cosine_distance, load_voiceprint, mean_vector


def test_cosine_distance_same_and_opposite():
    assert cosine_distance([1, 0], [2, 0]) == 0.0
    assert abs(cosine_distance([1, 0], [0, 1]) - 1.0) < 1e-9


def test_mean_vector():
    assert mean_vector([[1, 3], [3, 5]]) == [2.0, 4.0]


def test_choose_threshold_between_owner_and_others():
    assert choose_threshold([0.2, 0.3], [0.7, 0.9]) == 0.5


def test_choose_threshold_when_overlapping_trusts_owner_samples():
    assert abs(choose_threshold([0.2, 0.6], [0.5, 0.9]) - 0.66) < 1e-9


def test_voiceprint_accepts_owner_rejects_other():
    vectors = {b"me": [1.0, 0.1], b"other": [0.0, 1.0]}
    vp = VoicePrint([1.0, 0.0], threshold=0.3, embed=vectors.get)
    assert vp.matches(b"me") is True
    assert vp.matches(b"other") is False


def test_voiceprint_accepts_when_too_short_to_judge():
    vp = VoicePrint([1.0, 0.0], threshold=0.3, embed=lambda pcm: None)
    assert vp.matches(b"short") is True


def test_load_voiceprint_missing_file_returns_none(tmp_path):
    assert load_voiceprint(tmp_path / "nope.json", embed=lambda p: None) is None


def test_load_voiceprint_reads_vector_and_threshold(tmp_path):
    path = tmp_path / "vp.json"
    path.write_text(json.dumps({"vector": [1.0, 0.0], "threshold": 0.4}))
    vp = load_voiceprint(path, embed=lambda p: [1.0, 0.0])
    assert vp.threshold == 0.4 and vp.matches(b"x")
