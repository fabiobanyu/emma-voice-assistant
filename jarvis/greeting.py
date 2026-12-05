"""Sapaan saat asisten menyala, sesuai jam."""

from __future__ import annotations


def greeting_for(hour: int, name: str = "Emma") -> str:
    if 5 <= hour <= 10:
        return f"Good morning, sir! {name} is up and ready. What's the plan today?"
    if 11 <= hour <= 14:
        return f"Good afternoon, sir! {name} is online. Need a hand with anything?"
    if 15 <= hour <= 18:
        return f"Good evening, sir! {name} here, ready when you are."
    if hour >= 19:
        return f"Good night, sir! {name} is online. Let me know if you need anything."
    return "Good night, sir! Burning the midnight oil again? I'm right here if you need me."
