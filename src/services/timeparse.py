"""Parsing of the structured date/time strings tools receive.

The LLM resolves the caller's spoken words ("next Tuesday at 3") into an ISO
local date or datetime using the date injected in the prompt. These helpers
turn that into timezone-aware instants. Parsing is strict but tolerant of the
couple of shapes an LLM realistically emits.
"""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from src.services.errors import ValidationError

_DATETIME_FORMATS = ("%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M")


def parse_date(value: str) -> date:
    """Parse ``YYYY-MM-DD``."""

    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d").date()
    except ValueError as e:
        raise ValidationError(
            f"could not parse date {value!r}",
            speakable="Sorry, which day did you mean?",
        ) from e


def parse_local_datetime(value: str, tz: ZoneInfo) -> datetime:
    """Parse a local wall-clock datetime into an aware instant in ``tz``.

    DST is handled by ``zoneinfo``: a time in the spring-forward gap is shifted
    forward, and the fall-back repeated hour resolves to the first occurrence.
    """

    text = value.strip()
    for fmt in _DATETIME_FORMATS:
        try:
            naive = datetime.strptime(text, fmt)
        except ValueError:
            continue
        return naive.replace(tzinfo=tz)
    raise ValidationError(
        f"could not parse datetime {value!r}",
        speakable="Sorry, what day and time were you thinking?",
    )
