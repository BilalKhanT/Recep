"""Read repositories for scheduling reference data.

Raw SQL (via ``text``) because the schema uses Postgres-specific types; rows map
to frozen domain objects, which are all that leaves this package.
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain import Caller, Service, Staff, TimeRange, WeeklyHours


def _service(row: object) -> Service:
    r = row
    return Service(
        id=r.id,  # type: ignore[attr-defined]
        name=r.name,  # type: ignore[attr-defined]
        duration=timedelta(minutes=r.duration_min),  # type: ignore[attr-defined]
        buffer_before=timedelta(minutes=r.buffer_before_min),  # type: ignore[attr-defined]
        buffer_after=timedelta(minutes=r.buffer_after_min),  # type: ignore[attr-defined]
        price=r.price,  # type: ignore[attr-defined]
    )


class ServicesRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def find_by_name(self, business_id: int, name: str) -> Service | None:
        """Resolve the service the caller named. Exact case-insensitive match
        first, then a contains match, among active services."""

        rows = (
            await self._s.execute(
                text(
                    """
                    SELECT id, name, duration_min, buffer_before_min,
                           buffer_after_min, price
                    FROM services
                    WHERE business_id = :bid AND active
                    """
                ),
                {"bid": business_id},
            )
        ).all()
        needle = name.strip().lower()
        exact = [r for r in rows if r.name.lower() == needle]
        if exact:
            return _service(exact[0])
        partial = [r for r in rows if needle in r.name.lower() or r.name.lower() in needle]
        return _service(partial[0]) if partial else None

    async def staff_for_service(self, service_id: int) -> list[Staff]:
        rows = (
            await self._s.execute(
                text(
                    """
                    SELECT s.id, s.name
                    FROM staff s
                    JOIN staff_services ss ON ss.staff_id = s.id
                    WHERE ss.service_id = :sid AND s.active
                    ORDER BY s.id
                    """
                ),
                {"sid": service_id},
            )
        ).all()
        return [Staff(id=r.id, name=r.name) for r in rows]


class HoursRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def weekly_for_business(self, business_id: int) -> list[WeeklyHours]:
        rows = (
            await self._s.execute(
                text(
                    """
                    SELECT staff_id, weekday, start_local, end_local
                    FROM business_hours WHERE business_id = :bid
                    """
                ),
                {"bid": business_id},
            )
        ).all()
        return [
            WeeklyHours(
                staff_id=r.staff_id,
                weekday=r.weekday,
                start_local=r.start_local,
                end_local=r.end_local,
            )
            for r in rows
        ]


class ExceptionsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def in_window(
        self, business_id: int, window: TimeRange
    ) -> list[tuple[int | None, TimeRange]]:
        """Schedule exceptions overlapping ``window``. staff_id None = whole
        business."""

        rows = (
            await self._s.execute(
                text(
                    """
                    SELECT staff_id, lower(during) AS lo, upper(during) AS hi
                    FROM schedule_exceptions
                    WHERE business_id = :bid
                      AND during && tstzrange(:lo, :hi, '[)')
                    """
                ),
                {"bid": business_id, "lo": window.start, "hi": window.end},
            )
        ).all()
        return [(r.staff_id, TimeRange(r.lo, r.hi)) for r in rows]


class CallersRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get_or_create(self, business_id: int, phone_e164: str, name: str | None) -> Caller:
        row = (
            await self._s.execute(
                text(
                    """
                    SELECT id, phone_e164, name, email FROM callers
                    WHERE business_id = :bid AND phone_e164 = :phone
                    ORDER BY id LIMIT 1
                    """
                ),
                {"bid": business_id, "phone": phone_e164},
            )
        ).first()
        if row is not None:
            return Caller(id=row.id, phone_e164=row.phone_e164, name=row.name, email=row.email)
        created = (
            await self._s.execute(
                text(
                    """
                    INSERT INTO callers (business_id, phone_e164, name)
                    VALUES (:bid, :phone, :name)
                    RETURNING id, phone_e164, name, email
                    """
                ),
                {"bid": business_id, "phone": phone_e164, "name": name},
            )
        ).one()
        return Caller(
            id=created.id, phone_e164=created.phone_e164, name=created.name, email=created.email
        )

    async def get(self, caller_id: int) -> Caller | None:
        row = (
            await self._s.execute(
                text("SELECT id, phone_e164, name, email FROM callers WHERE id = :id"),
                {"id": caller_id},
            )
        ).first()
        return (
            Caller(id=row.id, phone_e164=row.phone_e164, name=row.name, email=row.email)
            if row
            else None
        )

    async def find_by_phone(self, business_id: int, phone_e164: str) -> list[Caller]:
        rows = (
            await self._s.execute(
                text(
                    """
                    SELECT id, phone_e164, name, email FROM callers
                    WHERE business_id = :bid AND phone_e164 = :phone ORDER BY id
                    """
                ),
                {"bid": business_id, "phone": phone_e164},
            )
        ).all()
        return [Caller(id=r.id, phone_e164=r.phone_e164, name=r.name, email=r.email) for r in rows]
