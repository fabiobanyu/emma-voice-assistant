"""Menggambar orb Jarvis sebagai gambar RGBA (premultiplied) dengan numpy, tanpa browser."""

from __future__ import annotations

import colorsys
import math
import random

import numpy as np

# Per status: warna dalam (HSL), warna luar (HSL), ukuran relatif, kekuatan glow, opasitas
PALETTE = {
    "idle": ((190, 0.85, 0.62), (220, 0.80, 0.45), 0.20, 0.35, 0.80),
    "listening": ((185, 0.95, 0.66), (205, 0.90, 0.50), 0.30, 0.85, 1.0),
    "thinking": ((265, 0.85, 0.70), (290, 0.75, 0.52), 0.27, 0.70, 1.0),
    "speaking": ((330, 0.90, 0.72), (385, 0.95, 0.62), 0.31, 0.95, 1.0),  # 385 = 25 + 360
    "error": ((360, 0.90, 0.65), (350, 0.80, 0.45), 0.26, 0.80, 1.0),
    "sleeping": ((210, 0.15, 0.55), (220, 0.12, 0.38), 0.15, 0.12, 0.45),
}

_GRID_CACHE: dict[int, tuple[np.ndarray, np.ndarray]] = {}


def _grid(size: int) -> tuple[np.ndarray, np.ndarray]:
    if size not in _GRID_CACHE:
        c = (size - 1) / 2
        y, x = np.mgrid[0:size, 0:size].astype(np.float32)
        _GRID_CACHE[size] = (x - c, y - c)
    return _GRID_CACHE[size]


def _rgb(h: float, s: float, l: float) -> np.ndarray:
    return np.array(colorsys.hls_to_rgb((h % 360) / 360, l, s), dtype=np.float32)


def _ease(cur: float, target: float, k: float) -> float:
    return cur + (target - cur) * k


def _ease_hue(cur: float, target: float, k: float) -> float:
    d = ((target - cur + 540) % 360) - 180
    return cur + d * k


class Animator:
    """Menyimpan nilai tampilan yang dihaluskan agar transisi antar status mulus."""

    def __init__(self) -> None:
        a, b, size, glow, alpha = PALETTE["idle"]
        self.a = list(a)
        self.b = list(b)
        self.size, self.glow, self.alpha = size, glow, alpha
        self.level = 0.0
        self.speak = 0.0
        self.state = "idle"
        self.caption = ""
        self._speak_target = 0.0
        self._speak_timer = 0.0

    def step(self, status: dict, dt: float) -> None:
        self.state = status.get("state", "idle")
        self.caption = status.get("caption", "") or ""
        a, b, size, glow, alpha = PALETTE.get(self.state, PALETTE["idle"])
        k = 1 - math.pow(0.0015, dt)
        self.a = [_ease_hue(self.a[0], a[0], k), _ease(self.a[1], a[1], k), _ease(self.a[2], a[2], k)]
        self.b = [_ease_hue(self.b[0], b[0], k), _ease(self.b[1], b[1], k), _ease(self.b[2], b[2], k)]
        self.size = _ease(self.size, size, k)
        self.glow = _ease(self.glow, glow, k)
        self.alpha = _ease(self.alpha, alpha, k)
        level = float(status.get("level", 0.0)) if self.state == "listening" else 0.0
        self.level = _ease(self.level, level, 1 - math.pow(0.0001, dt))
        if self.state == "speaking":
            self._speak_timer -= dt
            if self._speak_timer <= 0:
                self._speak_target = 0.25 + random.random() * 0.75
                self._speak_timer = 0.08 + random.random() * 0.14
        else:
            self._speak_target = 0.0
        self.speak = _ease(self.speak, self._speak_target, 1 - math.pow(0.002, dt))


def render_orb(anim: Animator, t: float, size: int = 200) -> np.ndarray:
    """Kembalikan gambar (size, size, 4) uint8, RGBA premultiplied, siap untuk layered window."""
    x, y = _grid(size)
    cap_shift = 8.0 if anim.caption else 0.0
    yy = y + cap_shift
    dist = np.sqrt(x * x + yy * yy)
    theta = np.arctan2(yy, x)

    breathe = math.sin(t * 1.6) * 0.012 if anim.state == "idle" else 0.0
    r = size * (anim.size + breathe + anim.level * 0.05 + anim.speak * 0.03)
    wobble = 0.022 + anim.speak * 0.07 + anim.level * 0.03
    noise = (
        np.sin(theta * 3 + t * 2.1) * 0.5 + np.sin(theta * 5 - t * 2.9) * 0.3 + np.sin(theta * 7 + t * 1.3) * 0.2
    )
    edge = r * (1 + noise * wobble)

    ca, cb = _rgb(*anim.a), _rgb(*anim.b)
    highlight = _rgb(anim.a[0], anim.a[1], min(0.92, anim.a[2] + 0.20))

    # Badan orb: gradasi radial dari titik kilau di kiri atas
    hx, hy = x + r * 0.35, yy + r * 0.40
    g = np.clip(np.sqrt(hx * hx + hy * hy) / (r * 1.4), 0, 1)[..., None]
    body = np.where(g < 0.5, highlight + (ca - highlight) * (g / 0.5), ca + (cb - ca) * ((g - 0.5) / 0.5))
    shine = np.clip(1 - np.sqrt(hx * hx + hy * hy) / (r * 0.6), 0, 1)[..., None] * 0.55
    body = body * (1 - shine) + shine
    body_a = np.clip(edge - dist + 0.75, 0, 1)  # tepi halus (anti-alias)

    # Cahaya luar
    glow_a = np.clip(1 - (dist - edge * 0.6) / (r * 1.5), 0, 1) ** 2 * 0.45 * anim.glow
    glow_rgb = np.broadcast_to(ca, body.shape)

    # Riak saat mendengar
    ring_a = np.zeros_like(dist)
    if anim.level > 0.02:
        for i in range(3):
            ph = (t * 0.9 + i / 3) % 1
            rad = r * (1.05 + ph * 0.8)
            ring_a = np.maximum(ring_a, np.clip(1.2 - np.abs(dist - rad), 0, 1) * (1 - ph) * 0.5 * anim.level)

    # Cincin berputar saat berpikir
    arc_a = np.zeros_like(dist)
    if anim.state == "thinking":
        for rad_f, speed, length in ((1.32, 3.2, 0.7), (1.5, -2.1, 0.45)):
            start = (t * speed) % (2 * math.pi)
            ang = (theta - start) % (2 * math.pi)
            on_arc = ang < math.pi * length
            arc_a = np.maximum(arc_a, np.where(on_arc, np.clip(2.0 - np.abs(dist - r * rad_f), 0, 1) * 0.9, 0))

    # Komposisi (premultiplied): glow + riak/cincin di bawah, badan di atas
    under_a = np.clip(glow_a + ring_a + arc_a, 0, 1)
    out_rgb = glow_rgb * under_a[..., None]
    out_rgb = body * body_a[..., None] + out_rgb * (1 - body_a[..., None])
    out_a = body_a + under_a * (1 - body_a)

    img = np.empty((size, size, 4), dtype=np.float32)
    img[..., :3] = out_rgb * anim.alpha
    img[..., 3] = out_a * anim.alpha
    img = (np.clip(img, 0, 1) * 255).astype(np.uint8)
    if anim.caption:
        img = _draw_caption(img, anim.caption)
    return img


def _draw_caption(img: np.ndarray, text: str) -> np.ndarray:
    from PIL import Image, ImageDraw, ImageFont

    size = img.shape[0]
    text = text if len(text) <= 34 else text[:33] + "…"
    try:
        font = ImageFont.truetype("segoeui.ttf", 11)
    except OSError:
        font = ImageFont.load_default()
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    w, h = right - left, bottom - top
    x0, y1 = (size - w) // 2 - 10, size - 10
    y0 = y1 - h - 8
    draw.rounded_rectangle((x0, y0, x0 + w + 20, y1), radius=(y1 - y0) // 2, fill=(12, 16, 30, 190))
    draw.text((x0 + 10 - left, y0 + 4 - top), text, font=font, fill=(238, 244, 255, 255))
    cap = np.asarray(layer).astype(np.float32) / 255
    cap_a = cap[..., 3:4]
    base = img.astype(np.float32) / 255
    out = np.empty_like(base)
    out[..., :3] = cap[..., :3] * cap_a + base[..., :3] * (1 - cap_a)  # premultiplied "over"
    out[..., 3:4] = cap_a + base[..., 3:4] * (1 - cap_a)
    return (np.clip(out, 0, 1) * 255).astype(np.uint8)
