"""Booking, rescheduling, cancellation and caller verification.

Writes follow propose -> confirm. ``propose`` validates policy and places a
short hold (the exclusion constraint is the real double-booking check);
``confirm`` commits it. Reschedule confirms the new hold and cancels the old one
in a single transaction, so the caller never ends up with zero or two bookings
(scheduling.md).
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from src.db.engine import Database
from src.db.repositories import (
    AppointmentsRepository,
    CallersRepository,
    HoldConflict,
    ServicesRepository,
)
from src.domain import Appointment, BusinessConfig, Caller, TimeRange
from src.services.availability import AvailabilityService, spread_across_day
from src.services.errors import DomainError, NotFoundError, SlotUnavailableError, ValidationError
from src.services.policies import BusinessPolicies
from src.services.speech import spoken_datetime, spoken_time

# Speakable confirmation codes: unambiguous characters, read out one by one.
_CODE_ALPHABET = "ACDEFHJKLMNPRTUVWXY349"
_CODE_LEN = 6


def _public_code() -> str:
    return "".join(secrets.choice(_CODE_ALPHABET) for _ in range(_CODE_LEN))


@dataclass(frozen=True, slots=True)
class BookingProposal:
    appointment_id: int
    public_code: str
    read_back: str
    start: datetime
    service_name: str
    staff_name: str


@dataclass(frozen=True, slots=True)
class VerificationResult:
    verified: bool
    caller: Caller | None
    appointments: tuple[Appointment, ...]


class BookingService:
    def __init__(self, db: Database, availability: AvailabilityService) -> None:
        self._db = db
        self._availability = availability

    async def propose(
        self,
        *,
        business: BusinessConfig,
        service_name: str,
        local_start: datetime,
        caller: Caller,
        idempotency_key: str,
        now: datetime | None = None,
    ) -> BookingProposal:
        now = now or datetime.now(UTC)
        policies = BusinessPolicies.from_mapping(business.policies)
        self._validate_timing(local_start, now=now, tz_business=business, policies=policies)

        async with self._db.session() as session:
            services = ServicesRepository(session)
            appts = AppointmentsRepository(session)
            service = await services.find_by_name(business.id, service_name)
            if service is None:
                raise NotFoundError(
                    f"no service {service_name!r}",
                    speakable=f"I don't see a service called {service_name}.",
                )
            staff = await services.staff_for_service(service.id)
            if not staff:
                raise NotFoundError(
                    "no staff for service",
                    speakable="I'm sorry, no one is available to do that.",
                )
            await appts.sweep_expired_holds(business.id)
            await self._enforce_booking_limit(appts, caller, policies)

            footprint = TimeRange(
                local_start - service.buffer_before,
                local_start + service.duration + service.buffer_after,
            )
            hold_expires_at = now + policies.hold_ttl
            chosen_id: int | None = None
            for member in staff:
                try:
                    appt_id, _created = await appts.insert_hold(
                        business_id=business.id,
                        staff_id=member.id,
                        service_id=service.id,
                        caller_id=caller.id,
                        footprint=footprint,
                        hold_expires_at=hold_expires_at,
                        idempotency_key=idempotency_key,
                        public_code=_public_code(),
                    )
                    chosen_id = appt_id
                    break
                except HoldConflict:
                    continue

            if chosen_id is None:
                raise await self._slot_taken_error(business, service_name, local_start, now)

            appt = await appts.get(chosen_id)
            assert appt is not None

        read_back = (
            f"a {appt.service_name} with {appt.staff_name} on "
            f"{spoken_datetime(appt.start, business.tz)}"
        )
        return BookingProposal(
            appointment_id=appt.id,
            public_code=appt.public_code,
            read_back=read_back,
            start=appt.start,
            service_name=appt.service_name,
            staff_name=appt.staff_name,
        )

    async def confirm(self, appointment_id: int) -> Appointment:
        async with self._db.session() as session:
            appt = await AppointmentsRepository(session).confirm(appointment_id)
        if appt is None:
            raise SlotUnavailableError(
                "hold expired",
                speakable="I'm sorry, that time just became unavailable. Shall I look for another?",
            )
        return appt

    async def propose_reschedule(
        self,
        *,
        business: BusinessConfig,
        existing: Appointment,
        new_local_start: datetime,
        caller: Caller,
        idempotency_key: str,
        now: datetime | None = None,
    ) -> BookingProposal:
        # A reschedule is a fresh hold for the same service at the new time.
        return await self.propose(
            business=business,
            service_name=existing.service_name,
            local_start=new_local_start,
            caller=caller,
            idempotency_key=idempotency_key,
            now=now,
        )

    async def confirm_reschedule(self, *, new_hold_id: int, old_appointment_id: int) -> Appointment:
        # One transaction: confirm the new hold and cancel the old appointment.
        async with self._db.session() as session:
            appts = AppointmentsRepository(session)
            new_appt = await appts.confirm(new_hold_id)
            if new_appt is None:
                raise SlotUnavailableError(
                    "new hold expired",
                    speakable="I'm sorry, that new time just became unavailable. "
                    "Shall I look for another?",
                )
            await appts.cancel(old_appointment_id)
        return new_appt

    def propose_cancellation(
        self, *, business: BusinessConfig, existing: Appointment, now: datetime | None = None
    ) -> str:
        now = now or datetime.now(UTC)
        policies = BusinessPolicies.from_mapping(business.policies)
        if existing.start - now < policies.cancellation_cutoff:
            hours = int(policies.cancellation_cutoff.total_seconds() // 3600)
            raise DomainError(
                "within cancellation cutoff",
                speakable=(
                    f"That appointment is within our {hours}-hour cancellation window, "
                    "so I can't cancel it here. I can take a message for the team."
                ),
            )
        return f"your {existing.service_name} on {spoken_datetime(existing.start, business.tz)}"

    async def confirm_cancellation(self, appointment_id: int) -> Appointment:
        async with self._db.session() as session:
            appt = await AppointmentsRepository(session).cancel(appointment_id)
        if appt is None:
            raise NotFoundError(
                "appointment not cancellable",
                speakable="I couldn't find that appointment to cancel.",
            )
        return appt

    async def appointments_for(self, caller_id: int) -> list[Appointment]:
        async with self._db.session() as session:
            return await AppointmentsRepository(session).find_upcoming_for_caller(caller_id)

    async def ensure_caller(
        self, business: BusinessConfig, phone_e164: str, name: str | None
    ) -> Caller:
        """Get or create the caller record for a booking (created at booking
        time, not at call start — scheduling.md)."""

        async with self._db.session() as session:
            return await CallersRepository(session).get_or_create(business.id, phone_e164, name)

    # --- internals ---------------------------------------------------------

    def _validate_timing(
        self,
        local_start: datetime,
        *,
        now: datetime,
        tz_business: BusinessConfig,
        policies: BusinessPolicies,
    ) -> None:
        if local_start < now + policies.min_notice:
            raise ValidationError(
                "too soon",
                speakable="That's a bit too soon. Could we pick a later time?",
            )
        if local_start > now + timedelta(days=policies.max_advance_days):
            raise ValidationError(
                "too far ahead",
                speakable=f"I can only book up to {policies.max_advance_days} days ahead.",
            )
        tz = tz_business.tz
        same_day = local_start.astimezone(tz).date() == now.astimezone(tz).date()
        if not policies.allow_same_day and same_day:
            raise ValidationError(
                "same day not allowed",
                speakable="I'm afraid we can't book for the same day. Could we pick another day?",
            )

    async def _enforce_booking_limit(
        self, appts: AppointmentsRepository, caller: Caller, policies: BusinessPolicies
    ) -> None:
        upcoming = await appts.find_upcoming_for_caller(caller.id)
        if len(upcoming) >= policies.max_active_bookings_per_caller:
            raise ValidationError(
                "booking limit reached",
                speakable="You already have the maximum number of upcoming appointments. "
                "You'll need to change one of those first.",
            )

    async def _slot_taken_error(
        self, business: BusinessConfig, service_name: str, local_start: datetime, now: datetime
    ) -> SlotUnavailableError:
        try:
            slots = await self._availability.find_slots(
                business, service_name, local_start.astimezone(business.tz).date(), now=now
            )
        except DomainError:
            slots = []
        nearest = spread_across_day(slots, limit=2)
        if nearest:
            times = " or ".join(spoken_time(s.start.astimezone(business.tz)) for s in nearest)
            speak = f"I'm sorry, that time was just taken. The closest I have is {times}."
        else:
            speak = "I'm sorry, that time was just taken and I don't see another opening that day."
        return SlotUnavailableError("slot taken", speakable=speak)


class VerificationService:
    """Phone match plus one factor (name on booking or confirmation code)
    before touching an existing appointment (security-and-privacy.md)."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def verify(
        self,
        *,
        business: BusinessConfig,
        caller_phone: str | None,
        name: str | None,
        confirmation_code: str | None,
    ) -> VerificationResult:
        async with self._db.session() as session:
            callers = CallersRepository(session)
            appts = AppointmentsRepository(session)

            if confirmation_code:
                appt = await appts.find_by_public_code(business.id, confirmation_code)
                if appt is not None:
                    caller = await callers.get(appt.caller_id)
                    if caller and self._name_or_phone_matches(caller, name, caller_phone):
                        upcoming = await appts.find_upcoming_for_caller(caller.id)
                        return VerificationResult(True, caller, tuple(upcoming))

            if caller_phone and name:
                for caller in await callers.find_by_phone(business.id, caller_phone):
                    if self._name_matches(caller, name):
                        upcoming = await appts.find_upcoming_for_caller(caller.id)
                        return VerificationResult(True, caller, tuple(upcoming))

        return VerificationResult(False, None, ())

    @staticmethod
    def _name_matches(caller: Caller, name: str | None) -> bool:
        if not name or not caller.name:
            return False
        a, b = caller.name.strip().lower(), name.strip().lower()
        return a == b or a.startswith(b) or b.startswith(a)

    def _name_or_phone_matches(self, caller: Caller, name: str | None, phone: str | None) -> bool:
        if phone and caller.phone_e164 == phone:
            return True
        return self._name_matches(caller, name)
