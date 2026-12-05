"""Seberapa cocok hasil pencarian dengan permintaan (toleran salah ejaan / salah dengar kecil)."""

from __future__ import annotations

import re
from difflib import SequenceMatcher


def words(text: str) -> list[str]:
    return re.sub(r"[\W_]+", " ", text.lower()).split()


def match_score(query: str, text: str) -> float:
    """Bagian kata kueri (0..1) yang muncul di teks; kata yang mirip (>= 0,8) dihitung cocok."""
    q, t = words(query), set(words(text))
    if not q:
        return 0.0
    hits = sum(1 for w in q if w in t or any(SequenceMatcher(None, w, x).ratio() >= 0.8 for x in t))
    return hits / len(q)
