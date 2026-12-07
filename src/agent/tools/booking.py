"""Booking tools: availability, propose/confirm, verify, reschedule, cancel.

Thin adapters: each validates, calls one service method, and returns a short
spoken result. Writes go through propose -> confirm; confirm takes no details,
it commits ``userdata.pending`` (tools-and-services.md). Later tools take a
1-based index into ``userdata.appointments``, never a raw id.
"""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from livekit.agents import RunContext, function_tool

from src.agent.state import PendingAction, Userdata
from src.agent.tools.guard import tool_guard
from src.domain import Appointment, CallOutcome, Slot
from src.services.availability import spread_across_day
from src.services.errors import ValidationError, VerificationRequiredError
from src.services.speech import spell_code, spoken_date, spoken_time
from src.services.timeparse import parse_date, parse_local_datetime


def _offer_slots(slots: list[Slot], business_tz: ZoneInfo) -> str:
    picked = spread_across_day(slots, limit=3)
    times = [spoken_time(s.start.astimezone(business_tz)) for s in picked]
    day_spoken = spoken_date(picked[0].start.astimezone(business_tz))
    if len(times) == 1:
        return f"I have {times[0]} on {day_spoken}. Would that work?"
    joined = ", ".join(times[:-1]) + f", or {times[-1]}"
    return f"I have {joined} on {day_spoken}. Which would you like?"


def _require_verified(ud: Userdata) -> None:
    if not ud.is_verified:
        raise VerificationRequiredError(
            "verification required",
            speakable="First I need to verify you. Can I take the name on the "
            "booking and your confirmation code?",
        )


def _pick(ud: Userdata, index: int) -> Appointment:
    if index < 1 or index > len(ud.appointments):
        raise ValidationError(
            "bad appointment index",
            speakable="I'm not sure which appointment you mean. Could you say which one?",
        )
    return ud.appointments[index - 1]


@function_tool
@tool_guard
async def find_available_slots(context: RunContext[Userdata], service: str, date: str) -> str:
    """Find open appointment times for a service on a given day.

    Use when the caller asks about availability or wants to book. Call once per
    day asked about.

    Args:
        service: The service name as the caller said it, e.g. "haircut".
        date: The day in YYYY-MM-DD, resolved from the caller's words using today's date.
    """
    ud = context.userdata
    day = parse_date(date)
    slots = await ud.deps.availability.find_slots(ud.business, service, day, now=datetime.now(UTC))
    if not slots:
        return (
            f"I'm sorry, I don't have any {service} openings on "
            f"{spoken_date(datetime(day.year, day.month, day.day, tzinfo=ud.business.tz))}. "
            "Would another day work?"
        )
    return _offer_slots(slots, ud.business.tz)


@function_tool
@tool_guard
async def propose_booking(
    context: RunContext[Userdata],
    service: str,
    start_time: str,
    customer_name: str,
    customer_phone: str,
) -> str:
    """Hold a slot and read the details back before booking. Does NOT book.

    Use after the caller has chosen a specific time and given their name and a
    phone number. Call confirm_pending_action only after they clearly say yes.

    Args:
        service: Service name as the caller said it.
        start_time: Local start time in YYYY-MM-DDTHH:MM (business time zone).
        customer_name: The caller's name.
        customer_phone: A callback number in E.164, e.g. +15551234567.
    """
    ud = context.userdata
    phone = customer_phone or ud.caller_phone
    if not phone:
        return "What's the best phone number for the booking?"
    local_start = parse_local_datetime(start_time, ud.business.tz)
    caller = await ud.deps.booking.ensure_caller(ud.business, phone, customer_name)
    ud.caller = caller
    proposal = await ud.deps.booking.propose(
        business=ud.business,
        service_name=service,
        local_start=local_start,
        caller=caller,
        idempotency_key=f"{ud.call_id}:propose:{service}:{start_time}",
    )
    ud.pending = PendingAction(
        kind="booking",
        read_back=proposal.read_back,
        held_appointment_id=proposal.appointment_id,
    )
    return f"I have {proposal.read_back}. Shall I book that?"


@function_tool
@tool_guard
async def confirm_pending_action(context: RunContext[Userdata]) -> str:
    """Commit the booking, reschedule or cancellation that was just read back.

    Use only after the caller has clearly said yes. Takes no details — it
    commits what is pending.
    """
    ud = context.userdata
    pending = ud.pending
    if pending is None:
        return "There's nothing waiting to confirm just yet."

    if pending.kind == "booking":
        assert pending.held_appointment_id is not None
        appt = await ud.deps.booking.confirm(pending.held_appointment_id)
        ud.outcome = CallOutcome.BOOKED
        ud.pending = None
        return (
            f"You're booked. Your confirmation code is {spell_code(appt.public_code)}. "
            "You'll get a text confirmation. Anything else?"
        )
    if pending.kind == "reschedule":
        assert pending.held_appointment_id is not None and pending.target_appointment_id is not None
        appt = await ud.deps.booking.confirm_reschedule(
            new_hold_id=pending.held_appointment_id,
            old_appointment_id=pending.target_appointment_id,
        )
        ud.outcome = CallOutcome.RESCHEDULED
        ud.pending = None
        return (
            f"Done, that's moved. Your confirmation code is still {spell_code(appt.public_code)}."
        )
    if pending.kind == "cancellation":
        assert pending.target_appointment_id is not None
        await ud.deps.booking.confirm_cancellation(pending.target_appointment_id)
        ud.outcome = CallOutcome.CANCELLED
        ud.pending = None
        return "That's cancelled. Is there anything else I can help with?"

    ud.pending = None
    return "There's nothing waiting to confirm just yet."


@function_tool
@tool_guard
async def verify_caller(context: RunContext[Userdata], name: str, confirmation_code: str) -> str:
    """Verify the caller before showing or changing an existing appointment.

    Use when the caller wants to look up, reschedule or cancel a booking.

    Args:
        name: The name on the booking.
        confirmation_code: Their confirmation code, if they have it (may be empty).
    """
    ud = context.userdata
    result = await ud.deps.verification.verify(
        business=ud.business,
        caller_phone=ud.caller_phone,
        name=name,
        confirmation_code=confirmation_code or None,
    )
    if not result.verified:
        # Never reveal whether a record exists (security-and-privacy.md).
        return (
            "I'm sorry, I couldn't match those details. Could you double-check the "
            "name on the booking and your confirmation code?"
        )
    ud.is_verified = True
    ud.caller = result.caller
    ud.appointments = list(result.appointments)
    return "Thanks, you're verified. How can I help with your appointment?"


@function_tool
@tool_guard
async def find_my_appointments(context: RunContext[Userdata]) -> str:
    """List the caller's upcoming appointments.

    Use after the caller is verified. If they are not verified yet, verify them
    first.
    """
    ud = context.userdata
    _require_verified(ud)
    if not ud.appointments:
        return "I don't see any upcoming appointments under your details."
    lines = [
        f"{i + 1}, your {a.service_name} on {spoken_date(a.start.astimezone(ud.business.tz))} "
        f"at {spoken_time(a.start.astimezone(ud.business.tz))}"
        for i, a in enumerate(ud.appointments[:3])
    ]
    return "You have " + "; ".join(lines) + ". Which one would you like to change?"


@function_tool
@tool_guard
async def propose_reschedule(
    context: RunContext[Userdata], appointment_index: int, new_start_time: str
) -> str:
    """Hold a new time for an existing appointment and read it back. Does NOT
    commit. Confirm only after the caller says yes.

    Args:
        appointment_index: Which appointment, as numbered when they were listed (1, 2, ...).
        new_start_time: New local start in YYYY-MM-DDTHH:MM (business time zone).
    """
    ud = context.userdata
    _require_verified(ud)
    existing = _pick(ud, appointment_index)
    assert ud.caller is not None
    new_local = parse_local_datetime(new_start_time, ud.business.tz)
    proposal = await ud.deps.booking.propose_reschedule(
        business=ud.business,
        existing=existing,
        new_local_start=new_local,
        caller=ud.caller,
        idempotency_key=f"{ud.call_id}:resched:{existing.id}:{new_start_time}",
    )
    ud.pending = PendingAction(
        kind="reschedule",
        read_back=proposal.read_back,
        held_appointment_id=proposal.appointment_id,
        target_appointment_id=existing.id,
    )
    return f"That would move it to {proposal.read_back}. Shall I reschedule it?"


@function_tool
@tool_guard
async def propose_cancellation(context: RunContext[Userdata], appointment_index: int) -> str:
    """Read back an appointment for cancellation. Does NOT cancel. Confirm only
    after the caller says yes.

    Args:
        appointment_index: Which appointment, as numbered when they were listed (1, 2, ...).
    """
    ud = context.userdata
    _require_verified(ud)
    existing = _pick(ud, appointment_index)
    read_back = ud.deps.booking.propose_cancellation(business=ud.business, existing=existing)
    ud.pending = PendingAction(
        kind="cancellation",
        read_back=read_back,
        target_appointment_id=existing.id,
    )
    return f"I'll cancel {read_back}. Shall I go ahead?"


BOOKING_TOOLS = [
    find_available_slots,
    propose_booking,
    confirm_pending_action,
    verify_caller,
    find_my_appointments,
    propose_reschedule,
    propose_cancellation,
]
