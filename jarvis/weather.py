"""Cuaca dari Open-Meteo (gratis, tanpa API key). Hanya koordinat kota yang dikirim."""

from __future__ import annotations

import json
from collections.abc import Callable
from urllib.parse import urlencode
from urllib.request import urlopen

FORECAST = "https://api.open-meteo.com/v1/forecast?"
GEOCODE = "https://geocoding-api.open-meteo.com/v1/search?"

# Kode cuaca WMO -> deskripsi singkat (bahasa Inggris; Emma menerjemahkan bila perlu)
WMO = {
    0: "clear sky", 1: "mostly clear", 2: "partly cloudy", 3: "overcast", 45: "fog", 48: "fog",
    51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 61: "light rain", 63: "rain", 65: "heavy rain",
    66: "freezing rain", 67: "freezing rain", 71: "light snow", 73: "snow", 75: "heavy snow", 80: "light showers",
    81: "showers", 82: "heavy showers", 95: "thunderstorm", 96: "thunderstorm with hail", 99: "thunderstorm with hail",
}


def _get_json(url: str) -> dict:
    with urlopen(url, timeout=8) as r:  # noqa: S310 - URL tetap ke Open-Meteo
        return json.loads(r.read().decode("utf-8"))


HERE_WORDS = ("sini", "here", "rumah", "home", "di sini")


class Weather:
    def __init__(self, fetch: Callable[[str], dict] = _get_json, home_city: str = "Jakarta") -> None:
        self._fetch = fetch
        self.home_city = home_city
        self._home: tuple[str, float, float] | None = None  # koordinat kota asal, dicari sekali

    def locate(self, city: str) -> tuple[str, float, float] | None:
        wanted = city.strip().lower()
        if not wanted or wanted in HERE_WORDS or wanted == self.home_city.lower():
            if self._home is None:
                self._home = self._geocode(self.home_city)
            return self._home
        return self._geocode(city)

    def _geocode(self, city: str) -> tuple[str, float, float] | None:
        data = self._fetch(GEOCODE + urlencode({"name": city, "count": 1, "language": "id"}))
        results = data.get("results") or []
        if not results:
            return None
        r = results[0]
        return r.get("name", city), float(r["latitude"]), float(r["longitude"])

    def today(self, city: str = "") -> str:
        """Ringkasan cuaca hari ini untuk dibacakan; kalimat 'unknown city' bila kota tidak ditemukan."""
        place = self.locate(city)
        if place is None:
            return f"I couldn't find a city called {city}."
        name, lat, lon = place
        data = self._fetch(FORECAST + urlencode({
            "latitude": lat, "longitude": lon,
            "current": "temperature_2m,weather_code",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
            "timezone": "Asia/Jakarta", "forecast_days": 1,
        }))
        cur, day = data.get("current", {}), data.get("daily", {})
        rain = (day.get("precipitation_probability_max") or [None])[0]
        parts = [
            f"Weather in {name}: now {cur.get('temperature_2m')}°C, {WMO.get(cur.get('weather_code'), 'unknown')}",
            f"today {WMO.get((day.get('weather_code') or [None])[0], 'mixed')}, "
            f"{(day.get('temperature_2m_min') or ['?'])[0]} to {(day.get('temperature_2m_max') or ['?'])[0]}°C",
        ]
        if rain is not None:
            parts.append(f"chance of rain {rain}%" + (" (suggest bringing an umbrella)" if rain >= 50 else ""))
        return "; ".join(parts) + "."
