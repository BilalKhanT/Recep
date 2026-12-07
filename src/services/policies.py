"""Booking policies, configurable per business, enforced in services.

Parsed from the ``businesses.policies`` JSON with safe defaults. The prompt may
mention policy, but these values decide (tools-and-services.md).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Any


@dataclass(frozen=True, slots=True)
class BusinessPolicies:
    min_notice: timedelta = timedelta(hours=2)
    max_advance_days: int = 60
    cancellation_cutoff: timedelta = timedelta(hours=24)
    max_active_bookings_per_caller: int = 3
    allow_same_day: bool = True
    require_email: bool = False
    slot_grid_minutes: int = 15
    hold_ttl: timedelta = timedelta(minutes=5)

    @classmethod
    def from_mapping(cls, raw: dict[str, Any] | None) -> BusinessPolicies:
        """Build from the stored JSON. Unknown keys are ignored; durations are
        given in minutes (``*_minutes``) or hours (``*_hours``) in storage."""

        raw = raw or {}
        d = cls()  # default instance (slotted dataclass defaults aren't class attrs)

        def _minutes(key: str, default: timedelta) -> timedelta:
            if f"{key}_minutes" in raw:
                return timedelta(minutes=float(raw[f"{key}_minutes"]))
            if f"{key}_hours" in raw:
                return timedelta(hours=float(raw[f"{key}_hours"]))
            return default

        return cls(
            min_notice=_minutes("min_notice", d.min_notice),
            max_advance_days=int(raw.get("max_advance_days", d.max_advance_days)),
            cancellation_cutoff=_minutes("cancellation_cutoff", d.cancellation_cutoff),
            max_active_bookings_per_caller=int(
                raw.get("max_active_bookings_per_caller", d.max_active_bookings_per_caller)
            ),
            allow_same_day=bool(raw.get("allow_same_day", d.allow_same_day)),
            require_email=bool(raw.get("require_email", d.require_email)),
            slot_grid_minutes=int(raw.get("slot_grid_minutes", d.slot_grid_minutes)),
            hold_ttl=_minutes("hold_ttl", d.hold_ttl),
        )
