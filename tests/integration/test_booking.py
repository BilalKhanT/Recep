"""Booking flow against a real Postgres (the DB is the double-booking guard)."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from src.domain import Appointment, AppointmentStatus
from src.services.booking import BookingProposal
from src.services.errors import DomainError, SlotUnavailableError

from tests.integration.conftest import BookingEnv

pytestmark = pytest.mark.integration


async def _count_appointments(env: BookingEnv) -> int:
    async with env.db.session() as s:
        return (
            await s.execute(
                text("SELECT count(*) FROM appointments WHERE business_id = :b"),
                {"b": env.business.id},
            )
        ).scalar_one()


async def test_concurrent_overlapping_holds_only_one_wins(env: BookingEnv) -> None:
    start = env.next_weekday_at(10)
    caller = await env.make_caller()

    async def book(key: str) -> object:
        try:
            return await env.booking.propose(
                business=env.business,
                service_name="Cleaning",
                local_start=start,
                caller=caller,
                idempotency_key=key,
            )
        except SlotUnavailableError as e:
            return e

    results = await asyncio.gather(book("A:propose"), book("B:propose"))
    proposals = [r for r in results if isinstance(r, BookingProposal)]
    conflicts = [r for r in results if isinstance(r, SlotUnavailableError)]
    assert len(proposals) == 1
    assert len(conflicts) == 1


async def test_idempotent_replay_returns_same_appointment(env: BookingEnv) -> None:
    start = env.next_weekday_at(10)
    caller = await env.make_caller()
    key = "call-X:propose:Cleaning"
    p1 = await env.booking.propose(
        business=env.business,
        service_name="Cleaning",
        local_start=start,
        caller=caller,
        idempotency_key=key,
    )
    p2 = await env.booking.propose(
        business=env.business,
        service_name="Cleaning",
        local_start=start,
        caller=caller,
        idempotency_key=key,
    )
    assert p1.appointment_id == p2.appointment_id
    assert await _count_appointments(env) == 1


async def test_reschedule_is_atomic(env: BookingEnv) -> None:
    caller = await env.make_caller()
    start1 = env.next_weekday_at(10)
    proposal = await env.booking.propose(
        business=env.business,
        service_name="Cleaning",
        local_start=start1,
        caller=caller,
        idempotency_key="k1",
    )
    appt = await env.booking.confirm(proposal.appointment_id)

    start2 = env.next_weekday_at(11)
    rp = await env.booking.propose_reschedule(
        business=env.business,
        existing=appt,
        new_local_start=start2,
        caller=caller,
        idempotency_key="k2",
    )
    new = await env.booking.confirm_reschedule(
        new_hold_id=rp.appointment_id, old_appointment_id=appt.id
    )

    upcoming = await env.booking.appointments_for(caller.id)
    assert len(upcoming) == 1  # never zero or two
    assert upcoming[0].id == new.id
    assert upcoming[0].start == start2.astimezone(UTC)


async def test_expired_hold_is_swept_and_slot_frees(env: BookingEnv) -> None:
    start = env.next_weekday_at(10)
    caller = await env.make_caller()
    p1 = await env.booking.propose(
        business=env.business,
        service_name="Cleaning",
        local_start=start,
        caller=caller,
        idempotency_key="k1",
    )
    # Force the hold to look expired.
    async with env.db.session() as s:
        await s.execute(
            text(
                "UPDATE appointments SET hold_expires_at = now() - interval '1 min' WHERE id = :i"
            ),
            {"i": p1.appointment_id},
        )
    # A fresh propose at the same slot should sweep the stale hold and succeed.
    p2 = await env.booking.propose(
        business=env.business,
        service_name="Cleaning",
        local_start=start,
        caller=caller,
        idempotency_key="k2",
    )
    assert p2.appointment_id != p1.appointment_id


def _appt(start: datetime) -> Appointment:
    return Appointment(
        id=1,
        public_code="ABC349",
        start=start,
        end=start + timedelta(minutes=30),
        status=AppointmentStatus.CONFIRMED,
        service_name="Cleaning",
        staff_name="Maria",
        caller_id=1,
    )


async def test_cancellation_within_cutoff_is_refused(env: BookingEnv) -> None:
    near = _appt(datetime.now(UTC) + timedelta(hours=1))  # inside the 24h cutoff
    with pytest.raises(DomainError):
        env.booking.propose_cancellation(business=env.business, existing=near)


async def test_cancellation_outside_cutoff_commits(env: BookingEnv) -> None:
    caller = await env.make_caller()
    start = env.next_weekday_at(10, days_ahead=14)  # well outside the cutoff
    proposal = await env.booking.propose(
        business=env.business,
        service_name="Cleaning",
        local_start=start,
        caller=caller,
        idempotency_key="k1",
    )
    appt = await env.booking.confirm(proposal.appointment_id)
    read_back = env.booking.propose_cancellation(business=env.business, existing=appt)
    assert read_back
    await env.booking.confirm_cancellation(appt.id)
    assert await env.booking.appointments_for(caller.id) == []


async def test_verification_requires_name_and_code(env: BookingEnv) -> None:
    caller = await env.make_caller(name="Dana", phone="+15550100999")
    start = env.next_weekday_at(10)
    proposal = await env.booking.propose(
        business=env.business,
        service_name="Cleaning",
        local_start=start,
        caller=caller,
        idempotency_key="k1",
    )
    appt = await env.booking.confirm(proposal.appointment_id)

    good = await env.verification.verify(
        business=env.business,
        caller_phone=None,
        name="Dana",
        confirmation_code=appt.public_code,
    )
    assert good.verified
    assert any(a.id == appt.id for a in good.appointments)

    bad = await env.verification.verify(
        business=env.business,
        caller_phone=None,
        name="Someone Else",
        confirmation_code=replace(appt, public_code="ZZZZZZ").public_code,
    )
    assert not bad.verified
