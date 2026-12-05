"""Jelaskan layar: ambil screenshot, kirim ke Gemini bersama pertanyaan Fabio, kembalikan penjelasannya."""

from __future__ import annotations

import io
from collections.abc import Callable

MAX_WIDTH = 1600

PROMPT = (
    "This is a screenshot of Fabio's screen (a data science student). Question: {q}\n"
    "Answer it from what is visible. If there is an error message, quote the key line, explain the likely cause "
    "and give the concrete fix. If he asks what something is, explain it simply. Be specific to what you see. "
    "Keep it under 120 words, plain sentences without markdown, because it will be read aloud."
)


def screenshot_jpeg() -> bytes:
    from PIL import ImageGrab

    img = ImageGrab.grab()  # layar utama; orb Emma tidak ikut tertangkap
    if img.width > MAX_WIDTH:
        img = img.resize((MAX_WIDTH, round(img.height * MAX_WIDTH / img.width)))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=80)
    return buf.getvalue()


def make_vision(api_key: str, model: str, grab: Callable[[], bytes] = screenshot_jpeg, client=None) -> Callable[[str], str]:
    def ask(question: str) -> str:
        from google import genai
        from google.genai import types

        c = client or genai.Client(api_key=api_key)
        image = grab()
        response = c.models.generate_content(
            model=model,
            contents=[types.Part.from_bytes(data=image, mime_type="image/jpeg"),
                      PROMPT.format(q=question.strip() or "What is on my screen?")],
        )
        return (response.text or "").strip() or "I couldn't make sense of the screen."

    return ask
