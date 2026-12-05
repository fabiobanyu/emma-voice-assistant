import pytest

from jarvis.greeting import greeting_for


@pytest.mark.parametrize(
    "hour, start",
    [
        (5, "Good morning"),
        (10, "Good morning"),
        (11, "Good afternoon"),
        (14, "Good afternoon"),
        (15, "Good evening"),
        (18, "Good evening"),
        (19, "Good night"),
        (23, "Good night"),
        (0, "Good night"),
        (4, "Good night"),
    ],
)
def test_greeting_matches_time_of_day(hour, start):
    assert greeting_for(hour).startswith(start + ", sir")


def test_late_night_greeting_is_different_from_evening_night():
    assert greeting_for(2) != greeting_for(21)


def test_greeting_uses_assistant_name():
    for hour in (2, 8, 12, 16, 21):
        text = greeting_for(hour, name="Emma")
        assert "Jarvis" not in text
    assert "Emma" in greeting_for(8, name="Emma")
