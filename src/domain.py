"""Shared domain value objects.

Immutable (frozen) data passed between layers. Services produce these from ORM
rows; the agent and API consume them. No SQLAlchemy, LiveKit or vendor types
appear here.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from datetime import datetime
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
