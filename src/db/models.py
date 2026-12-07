"""SQLAlchemy ORM models.

These mirror the authoritative schema in ``migrations/``. Only the tables the
current milestone reads or writes are modelled here; later phases add the rest
(appointments, staff, knowledge, outbox, ...) as they are wired up.

ORM instances never leave ``src/db`` — repositories map them to domain objects.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class BusinessRow(Base):
    __tablename__ = "businesses"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    slug: Mapped[str] = mapped_column(String, unique=True)
    name: Mapped[str] = mapped_column(String)
    business_type: Mapped[str] = mapped_column(String)
    # IANA time zone, e.g. "America/New_York". Validated in the app, never a
    # fixed UTC offset (scheduling.md).
    timezone: Mapped[str] = mapped_column(String)
    # Dialed number in E.164, used to resolve which business a call is for.
    phone_e164: Mapped[str | None] = mapped_column(String, nullable=True)
    agent_name: Mapped[str] = mapped_column(String, default="Alex")
    greeting: Mapped[str | None] = mapped_column(String, nullable=True)
    # Small FAQ rendered into the system prompt (rag.md "small knowledge" path).
    prompt_faq: Mapped[list[dict[str, str]]] = mapped_column(JSONB, default=list)
    # Booking policies (min_notice, cancellation_cutoff, ...). Used from Phase 2.
    policies: Mapped[dict[str, object]] = mapped_column(JSONB, default=dict)
    recording_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    transcript_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CallRow(Base):
    """Per-call record, persisted in the shutdown callback (observability.md)."""

    __tablename__ = "calls"

    # call_id is the LiveKit room name / job id — a natural, external key.
    call_id: Mapped[str] = mapped_column(String, primary_key=True)
    business_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("businesses.id"), nullable=True
    )
    channel: Mapped[str] = mapped_column(String)  # 'sip' | 'web'
    caller_phone_masked: Mapped[str | None] = mapped_column(String, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_s: Mapped[int | None] = mapped_column(Integer, nullable=True)
    outcome: Mapped[str] = mapped_column(String)
    ended_by: Mapped[str | None] = mapped_column(String, nullable=True)
    appointment_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String, nullable=True)
    llm_model: Mapped[str | None] = mapped_column(String, nullable=True)
    stt_model: Mapped[str | None] = mapped_column(String, nullable=True)
    tts_model: Mapped[str | None] = mapped_column(String, nullable=True)
    turn_count: Mapped[int] = mapped_column(Integer, default=0)
    tool_calls: Mapped[dict[str, int]] = mapped_column(JSONB, default=dict)
    latency_p50_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_p95_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    interruptions: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd_estimate: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String, nullable=True)
