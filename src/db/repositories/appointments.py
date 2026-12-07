"""Appointment persistence — the double-booking-critical repository.

``during`` stores the buffered footprint ``[start - buffer_before,
start + duration + buffer_after)``; the GiST exclusion constraint enforces no
two held/confirmed footprints overlap per staff member. Actual appointment
times are recovered by trimming the service buffers back off.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.repositories.outbox import OutboxRepository
from src.domain import Appointment, AppointmentStatus, TimeRange

# Postgres SQLSTATE for an exclusion-constraint violation.
_EXCLUSION_VIOLATION = "23P01"

# Shared SELECT that recovers actual start/end (buffers trimmed) + names.
_LOAD_SQL = """
    SELECT a.id, a.public_code, a.status, a.caller_id,
           lower(a.during) + make_interval(mins => sv.buffer_before_min) AS start_at,
           upper(a.during) - make_interval(mins => sv.buffer_after_min)  AS end_at,
           sv.name AS service_name, st.name AS staff_name
    FROM appointments a
    JOIN services sv ON sv.id = a.service_id
    JOIN staff st ON st.id = a.staff_id
    WHERE a.id = :id
"""


class HoldConflict(Exception):
    """Internal: the slot was taken (exclusion violation). The service turns
    this into a speakable ``SlotUnavailableError`` with alternatives."""


def _appointment(row: object) -> Appointment:
    r = row
    return Appointment(
        id=r.id,  # type: ignore[attr-defined]
        public_code=r.public_code,  # type: ignore[attr-defined]
        start=r.start_at,  # type: ignore[attr-defined]
        end=r.end_at,  # type: ignore[attr-defined]
        status=AppointmentStatus(r.status),  # type: ignore[attr-defined]
        service_name=r.service_name,  # type: ignore[attr-defined]
        staff_name=r.staff_name,  # type: ignore[attr-defined]
        caller_id=r.caller_id,  # type: ignore[attr-defined]
    )


class AppointmentsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def sweep_expired_holds(self, business_id: int) -> int:
        rows = (
            await self._s.execute(
                text(
                    """
                    DELETE FROM appointments
                    WHERE business_id = :bid AND status = 'held'
                      AND hold_expires_at < now()
                    RETURNING id
                    """
                ),
                {"bid": business_id},
            )
        ).all()
        return len(rows)

    async def busy_footprints(
        self, staff_ids: list[int], window: TimeRange
    ) -> dict[int, list[TimeRange]]:
        if not staff_ids:
            return {}
        rows = (
            await self._s.execute(
                text(
                    """
                    SELECT staff_id, lower(during) AS lo, upper(during) AS hi
                    FROM appointments
                    WHERE staff_id = ANY(:ids)
                      AND (status = 'confirmed'
                           OR (status = 'held' AND hold_expires_at > now()))
                      AND during && tstzrange(:lo, :hi, '[)')
                    """
                ),
                {"ids": staff_ids, "lo": window.start, "hi": window.end},
            )
        ).all()
        out: dict[int, list[TimeRange]] = {sid: [] for sid in staff_ids}
        for r in rows:
            out.setdefault(r.staff_id, []).append(TimeRange(r.lo, r.hi))
        return out

    async def insert_hold(
        self,
        *,
        business_id: int,
        staff_id: int,
        service_id: int,
        caller_id: int,
        footprint: TimeRange,
        hold_expires_at: datetime,
        idempotency_key: str,
        public_code: str,
        source: str = "voice",
    ) -> tuple[int, bool]:
        """Insert a held row. Returns (appointment_id, created).

        Replays of the same idempotency key return the existing row
        (created=False). A conflicting slot raises ``HoldConflict``.
        """

        try:
            row = (
                await self._s.execute(
                    text(
                        """
                        INSERT INTO appointments
                          (public_code, business_id, staff_id, service_id, caller_id,
                           during, status, hold_expires_at, idempotency_key, source)
                        VALUES
                          (:code, :bid, :staff, :svc, :caller,
                           tstzrange(:lo, :hi, '[)'), 'held', :expires, :idem, :source)
                        ON CONFLICT (idempotency_key) DO NOTHING
                        RETURNING id
                        """
                    ),
                    {
                        "code": public_code,
                        "bid": business_id,
                        "staff": staff_id,
                        "svc": service_id,
                        "caller": caller_id,
                        "lo": footprint.start,
                        "hi": footprint.end,
                        "expires": hold_expires_at,
                        "idem": idempotency_key,
                        "source": source,
                    },
                )
            ).first()
        except IntegrityError as e:
            if getattr(e.orig, "sqlstate", None) == _EXCLUSION_VIOLATION:
                raise HoldConflict() from e
            raise

        if row is not None:
            return (row.id, True)
        existing = (
            await self._s.execute(
                text("SELECT id FROM appointments WHERE idempotency_key = :idem"),
                {"idem": idempotency_key},
            )
        ).one()
        return (existing.id, False)

    async def get(self, appointment_id: int) -> Appointment | None:
        row = (await self._s.execute(text(_LOAD_SQL), {"id": appointment_id})).first()
        return _appointment(row) if row else None

    async def confirm(self, appointment_id: int) -> Appointment | None:
        """Commit a hold. Idempotent: confirming an already-confirmed row is a
        no-op. Returns None if the hold expired or vanished."""

        updated = (
            await self._s.execute(
                text(
                    """
                    UPDATE appointments SET status = 'confirmed', updated_at = now()
                    WHERE id = :id AND status = 'held'
                      AND (hold_expires_at IS NULL OR hold_expires_at > now())
                    RETURNING id
                    """
                ),
                {"id": appointment_id},
            )
        ).first()
        appt = await self.get(appointment_id)
        if appt is None:
            return None
        if updated is None and appt.status is not AppointmentStatus.CONFIRMED:
            return None  # hold expired / not confirmable
        if updated is not None:
            await OutboxRepository(self._s).enqueue(
                topic="appointment.confirmed",
                payload={"appointment_id": appt.id, "public_code": appt.public_code},
                business_id=None,
            )
        return appt

    async def cancel(self, appointment_id: int) -> Appointment | None:
        updated = (
            await self._s.execute(
                text(
                    """
                    UPDATE appointments SET status = 'cancelled', updated_at = now()
                    WHERE id = :id AND status = 'confirmed'
                    RETURNING id
                    """
                ),
                {"id": appointment_id},
            )
        ).first()
        appt = await self.get(appointment_id)
        if appt is None:
            return None
        if updated is not None:
            await OutboxRepository(self._s).enqueue(
                topic="appointment.cancelled",
                payload={"appointment_id": appt.id, "public_code": appt.public_code},
                business_id=None,
            )
        return appt

    async def find_upcoming_for_caller(self, caller_id: int) -> list[Appointment]:
        rows = (
            await self._s.execute(
                text(
                    """
                    SELECT a.id, a.public_code, a.status, a.caller_id,
                           lower(a.during)
                               + make_interval(mins => sv.buffer_before_min) AS start_at,
                           upper(a.during)
                               - make_interval(mins => sv.buffer_after_min) AS end_at,
                           sv.name AS service_name, st.name AS staff_name
                    FROM appointments a
                    JOIN services sv ON sv.id = a.service_id
                    JOIN staff st ON st.id = a.staff_id
                    WHERE a.caller_id = :cid AND a.status = 'confirmed'
                      AND upper(a.during) > now()
                    ORDER BY lower(a.during)
                    """
                ),
                {"cid": caller_id},
            )
        ).all()
        return [_appointment(r) for r in rows]

    async def find_by_public_code(self, business_id: int, code: str) -> Appointment | None:
        row = (
            await self._s.execute(
                text(
                    """
                    SELECT a.id, a.public_code, a.status, a.caller_id,
                           lower(a.during)
                               + make_interval(mins => sv.buffer_before_min) AS start_at,
                           upper(a.during)
                               - make_interval(mins => sv.buffer_after_min) AS end_at,
                           sv.name AS service_name, st.name AS staff_name
                    FROM appointments a
                    JOIN services sv ON sv.id = a.service_id
                    JOIN staff st ON st.id = a.staff_id
                    WHERE a.business_id = :bid AND upper(a.public_code) = upper(:code)
                    ORDER BY a.id DESC LIMIT 1
                    """
                ),
                {"bid": business_id, "code": code},
            )
        ).first()
        return _appointment(row) if row else None
