"""Local datetime parsing, including a DST spring-forward input."""

from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest
from src.services.errors import ValidationError
from src.services.timeparse import parse_date, parse_local_datetime

NY = ZoneInfo("America/New_York")


def test_parse_date() -> None:
    assert parse_date("2026-12-09") == date(2026, 12, 9)


@pytest.mark.parametrize(
    "value",
    ["2026-12-09T15:30", "2026-12-09T15:30:00", "2026-12-09 15:30"],
)
def test_parse_local_datetime_shapes(value: str) -> None:
    dt = parse_local_datetime(value, NY)
    # 15:30 EST = 20:30 UTC on a winter date.
    assert dt.astimezone(UTC) == datetime(2026, 12, 9, 20, 30, tzinfo=UTC)


def test_spring_forward_gap_does_not_crash() -> None:
    # 2026-03-08 02:30 America/New_York is in the DST gap (clocks jump 2->3am).
    dt = parse_local_datetime("2026-03-08T02:30", NY)
    # zoneinfo resolves the gap deterministically; just assert it is a valid UTC instant.
    assert dt.astimezone(UTC).tzinfo is UTC


@pytest.mark.parametrize("bad", ["not-a-date", "2026/12/09 3pm", ""])
def test_bad_input_raises_speakable(bad: str) -> None:
    with pytest.raises(ValidationError) as ei:
        parse_local_datetime(bad, NY)
    assert ei.value.speakable
