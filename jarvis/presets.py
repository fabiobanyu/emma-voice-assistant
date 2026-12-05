"""Preset kerja (buka banyak hal sekaligus) dan kontak WhatsApp. Keduanya file JSON di Documents\\Emma
yang bisa diedit sendiri."""

from __future__ import annotations

import difflib
import json
import re
from pathlib import Path
from urllib.parse import quote

DEFAULT_PRESETS = {
    "kuliah": [
        {"aplikasi": "Claude"},
        {"url": "https://drive.google.com/drive/my-drive"},
        {"folder": "Documents"},
        {"spotify": "lofi study"},
    ],
    "santai": [
        {"aplikasi": "Discord"},
        {"aplikasi": "Steam"},
        {"spotify": "chill hits"},
    ],
}
DEFAULT_CONTACTS = {"Contoh Nama": "6281234567890"}


def emma_dir(home: Path | str | None = None) -> Path:
    return Path(home or Path.home()) / "Documents" / "Emma"


def _load(path: Path, default: dict) -> dict:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(default, ensure_ascii=False, indent=2), encoding="utf-8")
        return dict(default)
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _best(name: str, keys: list[str]) -> str | None:
    wanted = name.strip().lower()
    wanted = re.sub(r"^(mode|preset)\s+", "", wanted)
    lower = {k.lower(): k for k in keys}
    if wanted in lower:
        return lower[wanted]
    contains = [k for low, k in lower.items() if wanted and (wanted in low or low in wanted)]
    if contains:
        return min(contains, key=len)
    close = difflib.get_close_matches(wanted, list(lower), n=1, cutoff=0.6)
    return lower[close[0]] if close else None


class Presets:
    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path is not None else emma_dir() / "preset.json"

    def all(self) -> dict:
        return _load(self.path, DEFAULT_PRESETS)

    def find(self, name: str) -> tuple[str, list[dict]] | None:
        data = self.all()
        key = _best(name, list(data))
        return (key, list(data[key])) if key else None


def normalize_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("0"):
        digits = "62" + digits[1:]  # 0812... -> 62812...
    return digits


class Contacts:
    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path is not None else emma_dir() / "kontak.json"

    def all(self) -> dict:
        return {k: v for k, v in _load(self.path, DEFAULT_CONTACTS).items() if k != "Contoh Nama"}

    def find(self, name: str) -> tuple[str, str] | None:
        data = self.all()
        key = _best(name, list(data))
        return (key, normalize_phone(str(data[key]))) if key else None


def whatsapp_url(text: str, phone: str = "") -> str:
    """URI WhatsApp Desktop: membuka chat dengan pesan terisi (tidak terkirim sampai Fabio menekan Enter)."""
    q = f"phone={phone}&text={quote(text)}" if phone else f"text={quote(text)}"
    return "whatsapp://send?" + q
