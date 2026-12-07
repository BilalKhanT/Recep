"""Availability computation.

The hard part — turning business hours, exceptions and existing bookings into
offerable slots — is a **pure function** that takes plain data and returns
ranges, so it is unit-testable without a database (scheduling.md). The service
layer loads the data and attaches staff.

Convention: a stored appointment occupies a *buffered footprint*
``[start - buffer_before, start + duration + buffer_after)``. A candidate slot
is free when its own footprint overlaps no blocked footprint and the actual
appointment time fits within open hours.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from src.db.engine import Database
from src.db.repositories import (
    AppointmentsRepository,
    ExceptionsRepository,
    HoursRepository,
    ServicesRepository,
)
from src.domain import BusinessConfig, Service, Slot, Staff, TimeRange, WeeklyHours
from src.services.errors import NotFoundError
from src.services.policies import BusinessPolicies


def _localize(day: date, t: time, tz: ZoneInfo) -> datetime:
    """Local wall-clock time on ``day`` as a UTC instant (DST-correct)."""

    return datetime(day.year, day.month, day.day, t.hour, t.minute, tzinfo=tz).astimezone(UTC)


def compute_slots_for_staff(
    *,
    day: date,
    tz: ZoneInfo,
    now: datetime,
    service: Service,
    open_intervals_local: list[tuple[time, time]],
    blocked_footprints: list[TimeRange],
    grid_minutes: int,
    min_notice: timedelta,
    max_advance_days: int,
    allow_same_day: bool,
) -> list[TimeRange]:
    """Return free actual-appointment ranges ``[start, start+duration)`` (UTC).

    ``blocked_footprints`` are existing buffered footprints plus schedule
    exceptions, already in UTC. ``now`` is timezone-aware.
    """

    if grid_minutes <= 0:
        raise ValueError("grid_minutes must be positive")

    earliest = now + min_notice
    latest = now + timedelta(days=max_advance_days)
    today_local = now.astimezone(tz).date()
    grid = timedelta(minutes=grid_minutes)

    free: list[TimeRange] = []
    for start_local, end_local in open_intervals_local:
        open_start = _localize(day, start_local, tz)
        open_end = _localize(day, end_local, tz)

        candidate = open_start
        while candidate + service.duration <= open_end:
            appt = TimeRange(candidate, candidate + service.duration)
            footprint = TimeRange(
                candidate - service.buffer_before,
                candidate + service.duration + service.buffer_after,
            )
            if _is_bookable(
                appt=appt,
                footprint=footprint,
                blocked=blocked_footprints,
                earliest=earliest,
                latest=latest,
                allow_same_day=allow_same_day,
                today_local=today_local,
                tz=tz,
            ):
                free.append(appt)
            candidate += grid

    return free


def _is_bookable(
    *,
    appt: TimeRange,
    footprint: TimeRange,
    blocked: list[TimeRange],
    earliest: datetime,
    latest: datetime,
    allow_same_day: bool,
    today_local: date,
    tz: ZoneInfo,
) -> bool:
    if appt.start < earliest or appt.start > latest:
        return False
    if not allow_same_day and appt.start.astimezone(tz).date() == today_local:
        return False
    return all(not footprint.overlaps(b) for b in blocked)


def spread_across_day[T: TimeRange | Slot](items: list[T], *, limit: int = 3) -> list[T]:
    """Pick up to ``limit`` items spread across the day (morning, midday, late)
    rather than the first few in a row (scheduling.md)."""

    if len(items) <= limit:
        return items
    ordered = sorted(items, key=lambda s: s.start)
    step = (len(ordered) - 1) / (limit - 1)
    return [ordered[round(i * step)] for i in range(limit)]


def _day_window_utc(day: date, tz: ZoneInfo) -> TimeRange:
    start = datetime(day.year, day.month, day.day, tzinfo=tz).astimezone(UTC)
    end = (datetime(day.year, day.month, day.day, tzinfo=tz) + timedelta(days=1)).astimezone(UTC)
    return TimeRange(start, end)


def _intervals_for(
    hours: list[WeeklyHours], staff_id: int, weekday: int
) -> list[tuple[time, time]]:
    return [
        (h.start_local, h.end_local)
        for h in hours
        if h.weekday == weekday and (h.staff_id is None or h.staff_id == staff_id)
    ]


class AvailabilityService:
    """Loads scheduling data and runs the pure availability function."""

    def __init__(self, db: Database) -> None:
        self._db = db

    async def find_slots(
        self, business: BusinessConfig, service_name: str, day: date, *, now: datetime
    ) -> list[Slot]:
        policies = BusinessPolicies.from_mapping(business.policies)
        window = _day_window_utc(day, business.tz)

        async with self._db.session() as session:
            services = ServicesRepository(session)
            service = await services.find_by_name(business.id, service_name)
            if service is None:
                raise NotFoundError(
                    f"no service matching {service_name!r}",
                    speakable=f"I don't see a service called {service_name}.",
                )
            staff = await services.staff_for_service(service.id)
            if not staff:
                raise NotFoundError(
                    f"no staff for service {service.id}",
                    speakable="I'm sorry, no one is set up to do that right now.",
                )
            hours = await HoursRepository(session).weekly_for_business(business.id)
            exceptions = await ExceptionsRepository(session).in_window(business.id, window)
            busy = await AppointmentsRepository(session).busy_footprints(
                [s.id for s in staff], window
            )

        return self._slots(
            day=day,
            business=business,
            service=service,
            staff=staff,
            hours=hours,
            exceptions=exceptions,
            busy=busy,
            policies=policies,
            now=now,
        )

    def _slots(
        self,
        *,
        day: date,
        business: BusinessConfig,
        service: Service,
        staff: list[Staff],
        hours: list[WeeklyHours],
        exceptions: list[tuple[int | None, TimeRange]],
        busy: dict[int, list[TimeRange]],
        policies: BusinessPolicies,
        now: datetime,
    ) -> list[Slot]:
        weekday = day.weekday()  # 0 = Monday, matches the schema
        by_start: dict[datetime, Slot] = {}
        for member in staff:
            intervals = _intervals_for(hours, member.id, weekday)
            if not intervals:
                continue
            blocked = list(busy.get(member.id, []))
            blocked += [rng for sid, rng in exceptions if sid is None or sid == member.id]
            ranges = compute_slots_for_staff(
                day=day,
                tz=business.tz,
                now=now,
                service=service,
                open_intervals_local=intervals,
                blocked_footprints=blocked,
                grid_minutes=policies.slot_grid_minutes,
                min_notice=policies.min_notice,
                max_advance_days=policies.max_advance_days,
                allow_same_day=policies.allow_same_day,
            )
            for r in ranges:
                by_start.setdefault(r.start, Slot(r.start, r.end, member.id, member.name))
        return sorted(by_start.values(), key=lambda s: s.start)
