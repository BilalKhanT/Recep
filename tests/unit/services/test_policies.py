"""Policy parsing uses defaults and reads minute/hour durations."""

from __future__ import annotations

from datetime import timedelta

from src.services.policies import BusinessPolicies


def test_defaults_when_empty() -> None:
    p = BusinessPolicies.from_mapping(None)
    assert p.min_notice == timedelta(hours=2)
    assert p.max_advance_days == 60
    assert p.slot_grid_minutes == 15
    assert p.hold_ttl == timedelta(minutes=5)
    assert p.allow_same_day is True


def test_reads_minutes_and_hours_and_overrides() -> None:
    p = BusinessPolicies.from_mapping(
        {
            "min_notice_minutes": 30,
            "cancellation_cutoff_hours": 48,
            "max_advance_days": 14,
            "allow_same_day": False,
            "slot_grid_minutes": 20,
        }
    )
    assert p.min_notice == timedelta(minutes=30)
    assert p.cancellation_cutoff == timedelta(hours=48)
    assert p.max_advance_days == 14
    assert p.allow_same_day is False
    assert p.slot_grid_minutes == 20
