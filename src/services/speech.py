"""Formatting instants as natural spoken phrases (voice-agent.md).

Times are rendered in the business time zone, never as ISO. Numbers stay as
digits — the TTS verbalizes "3:30" and "45 dollars" naturally.
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo


def _ordinal(day: int) -> str:
    suffix = "th" if 11 <= day % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
    return f"{day}{suffix}"


def spoken_date(local: datetime) -> str:
    """e.g. 'Tuesday the 9th of December'."""

    return f"{local:%A} the {_ordinal(local.day)} of {local:%B}"


def spoken_time(local: datetime) -> str:
    """e.g. '3:30 in the afternoon'."""

    hour12 = local.hour % 12 or 12
    minute = f":{local.minute:02d}" if local.minute else ""
    if local.hour < 12:
        part = "in the morning"
    elif local.hour < 18:
        part = "in the afternoon"
    else:
        part = "in the evening"
    return f"{hour12}{minute} {part}"


def spoken_datetime(instant: datetime, tz: ZoneInfo) -> str:
    """e.g. 'Tuesday the 9th of December at 3:30 in the afternoon'."""

    local = instant.astimezone(tz)
    return f"{spoken_date(local)} at {spoken_time(local)}"


def spell_code(code: str) -> str:
    """Space out a confirmation code so the TTS reads it character by character
    (voice-agent.md)."""

    return " ".join(code)
