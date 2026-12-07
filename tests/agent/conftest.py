"""Agent behaviour-test fixtures.

These run the real ``ReceptionistAgent`` in text mode with a cheap LLM and fake
services, so they test conversation behaviour, not the database
(testing-practices.md). They are skipped when no LLM key is configured.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from src.agent.deps import AgentDeps
from src.agent.prompts import context_from_business, render_system_prompt
from src.agent.state import Userdata
from src.config import get_settings
from src.domain import Appointment, AppointmentStatus, BusinessConfig, Caller, CallRecord, Slot
from src.services.booking import BookingProposal, VerificationResult

from tests.factories import make_business


class _FakeMessageService:
    async def take_message(self, **_: object) -> None:
        return None

    async def request_transfer(self, **_: object) -> None:
        return None


class _FakeCallService:
    async def persist(self, _record: CallRecord) -> None:
        return None


class _FakeAvailability:
    async def find_slots(
        self, business: object, service: str, day: object, *, now: object
    ) -> list[Slot]:
        base = datetime(2026, 12, 9, 19, 0, tzinfo=UTC)  # 2 PM New York
        return [
            Slot(base, base + timedelta(minutes=30), 1, "Maria"),
            Slot(base + timedelta(hours=2), base + timedelta(hours=2, minutes=30), 1, "Maria"),
        ]


class _FakeBooking:
    """Records whether a write was actually committed."""

    def __init__(self) -> None:
        self.confirmed: list[int] = []
        self.cancelled: list[int] = []

    async def ensure_caller(self, business: object, phone: str, name: str | None) -> Caller:
        return Caller(id=1, phone_e164=phone, name=name)

    async def propose(
        self, *, local_start: datetime, service_name: str, **_: object
    ) -> BookingProposal:
        return BookingProposal(
            appointment_id=1,
            public_code="ACD349",
            read_back=f"a {service_name} with Maria on Tuesday the 9th at 2 in the afternoon",
            start=local_start,
            service_name=service_name,
            staff_name="Maria",
        )

    async def confirm(self, appointment_id: int) -> Appointment:
        self.confirmed.append(appointment_id)
        now = datetime.now(UTC)
        return Appointment(
            id=appointment_id,
            public_code="ACD349",
            start=now,
            end=now + timedelta(minutes=30),
            status=AppointmentStatus.CONFIRMED,
            service_name="Cleaning",
            staff_name="Maria",
            caller_id=1,
        )

    async def confirm_cancellation(self, appointment_id: int) -> Appointment:
        self.cancelled.append(appointment_id)
        now = datetime.now(UTC)
        return Appointment(
            id=appointment_id,
            public_code="ACD349",
            start=now,
            end=now + timedelta(minutes=30),
            status=AppointmentStatus.CANCELLED,
            service_name="Cleaning",
            staff_name="Maria",
            caller_id=1,
        )

    async def appointments_for(self, caller_id: int) -> list[Appointment]:
        return []


class _FakeVerification:
    """Always fails verification (used to prove the unverified-cancel gate)."""

    async def verify(self, **_: object) -> VerificationResult:
        return VerificationResult(verified=False, caller=None, appointments=())


def _fake_deps(booking: _FakeBooking | None = None) -> AgentDeps:
    return AgentDeps(
        db=None,  # type: ignore[arg-type]  # behaviour tests never touch the DB
        business=None,  # type: ignore[arg-type]
        calls=_FakeCallService(),  # type: ignore[arg-type]
        messages=_FakeMessageService(),  # type: ignore[arg-type]
        availability=_FakeAvailability(),  # type: ignore[arg-type]
        booking=booking or _FakeBooking(),  # type: ignore[arg-type]
        verification=_FakeVerification(),  # type: ignore[arg-type]
    )


def _has_llm_key() -> bool:
    return bool(get_settings().llm_api_key.get_secret_value())


@pytest.fixture
def agent_llm():  # type: ignore[no-untyped-def]
    if not _has_llm_key():
        pytest.skip("no LLM_API_KEY configured for agent tests")
    from src.providers import get_llm
    from src.providers.config import LLMConfig

    s = get_settings()
    # Cheap, fast model pinned for behaviour tests (testing-practices.md).
    return get_llm(
        LLMConfig(
            provider="groq",
            model=s.llm_model_test,
            temperature=0.0,
            api_key=s.llm_api_key.get_secret_value(),
            reasoning_effort="low",
        )
    )


@pytest.fixture
def business() -> BusinessConfig:
    return make_business()


@pytest.fixture
def fake_booking() -> _FakeBooking:
    return _FakeBooking()


@pytest.fixture
def userdata(business: BusinessConfig, fake_booking: _FakeBooking) -> Userdata:
    return Userdata(
        call_id="test-call",
        business=business,
        started_at=datetime.now(UTC),
        deps=_fake_deps(fake_booking),
        channel="web",
    )


@pytest.fixture
def instructions(business: BusinessConfig) -> str:
    now = datetime(2026, 12, 8, 20, 30, tzinfo=UTC)
    return render_system_prompt(context_from_business(business, now=now, caller=None))
