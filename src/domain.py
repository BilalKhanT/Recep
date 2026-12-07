"""Shared domain value objects.

Immutable (frozen) data passed between layers. Services produce these from ORM
rows; the agent and API consume them. No SQLAlchemy, LiveKit or vendor types
appear here.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo


class CallOutcome(enum.StrEnum):
    """Terminal state of a call, persisted on the call record."""

    IN_PROGRESS = "in_progress"
    BOOKED = "booked"
    RESCHEDULED = "rescheduled"
    CANCELLED = "cancelled"
    FAQ_ANSWERED = "faq_answered"
    TRANSFERRED = "transferred"
    MESSAGE_TAKEN = "message_taken"
    ABANDONED = "abandoned"


@dataclass(frozen=True, slots=True)
class FaqItem:
    question: str
    answer: str


@dataclass(frozen=True, slots=True)
class BusinessConfig:
    """Everything a call needs about the business, loaded once at call start."""

    id: int
    slug: str
    name: str
    business_type: str
    timezone: str  # IANA name
    agent_name: str
    greeting: str | None
    faq: tuple[FaqItem, ...] = ()
    policies: dict[str, object] = field(default_factory=dict[str, object])
    recording_enabled: bool = False
    transcript_enabled: bool = False
    phone_e164: str | None = None
    # Business-specific vocabulary fed to STT as context/keyword boosts
    # (service names, staff names). Populated from Phase 2 onward.
    stt_keywords: tuple[str, ...] = ()

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


@dataclass(frozen=True, slots=True)
class Caller:
    id: int
    phone_e164: str
    name: str | None = None
    email: str | None = None


# --- Scheduling value objects (scheduling.md) ------------------------------


class AppointmentStatus(enum.StrEnum):
    HELD = "held"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    COMPLETED = "completed"
    NO_SHOW = "no_show"


@dataclass(frozen=True, slots=True)
class TimeRange:
    """A half-open UTC interval ``[start, end)``."""

    start: datetime
    end: datetime

    def overlaps(self, other: TimeRange) -> bool:
        # Half-open: back-to-back ranges do not overlap (scheduling.md).
        return self.start < other.end and other.start < self.end


@dataclass(frozen=True, slots=True)
class Service:
    id: int
    name: str
    duration: timedelta
    buffer_before: timedelta = timedelta()
    buffer_after: timedelta = timedelta()
    price: Decimal | None = None


@dataclass(frozen=True, slots=True)
class Staff:
    id: int
    name: str


@dataclass(frozen=True, slots=True)
class WeeklyHours:
    """A weekly open-hours rule. ``staff_id`` None means it applies to the whole
    business. Weekday is 0=Monday (matches the schema)."""

    staff_id: int | None
    weekday: int
    start_local: time
    end_local: time


@dataclass(frozen=True, slots=True)
class Slot:
    """An offerable appointment start, in UTC. ``start``/``end`` are the actual
    appointment times (buffers are tracked separately on the service)."""

    start: datetime
    end: datetime
    staff_id: int
    staff_name: str


@dataclass(frozen=True, slots=True)
class Appointment:
    id: int
    public_code: str
    start: datetime  # actual appointment start (UTC), buffers excluded
    end: datetime
    status: AppointmentStatus
    service_name: str
    staff_name: str
    caller_id: int


@dataclass(frozen=True, slots=True)
class CallRecord:
    """Immutable snapshot persisted at call end (observability.md)."""

    call_id: str
    channel: str
    started_at: datetime
    outcome: CallOutcome
    business_id: int | None = None
    caller_phone_masked: str | None = None
    ended_at: datetime | None = None
    duration_s: int | None = None
    ended_by: str | None = None
    prompt_version: str | None = None
    llm_model: str | None = None
    stt_model: str | None = None
    tts_model: str | None = None
    turn_count: int = 0
    error_code: str | None = None
