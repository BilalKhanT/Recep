"""Domain value objects are immutable and behave as expected."""

from __future__ import annotations

import dataclasses
from zoneinfo import ZoneInfo

import pytest
from src.domain import CallOutcome

from tests.factories import make_business


def test_business_tz_is_zoneinfo() -> None:
    business = make_business(timezone="Asia/Karachi")
    assert business.tz == ZoneInfo("Asia/Karachi")


def test_business_config_is_frozen() -> None:
    business = make_business()
    with pytest.raises(dataclasses.FrozenInstanceError):
        business.name = "changed"  # type: ignore[misc]


def test_call_outcome_values() -> None:
    assert CallOutcome.IN_PROGRESS == "in_progress"
    assert CallOutcome.BOOKED == "booked"
