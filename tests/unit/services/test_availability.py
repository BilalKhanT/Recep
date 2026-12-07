"""Pure availability logic: grid, buffers, notice, advance, half-open, DST."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from src.domain import Service, TimeRange
from src.services.availability import compute_slots_for_staff, spread_across_day

NY = ZoneInfo("America/New_York")


def _svc(duration_min: int = 30, bb: int = 0, ba: int = 0) -> Service:
    return Service(
        id=1,
        name="haircut",
        duration=timedelta(minutes=duration_min),
        buffer_before=timedelta(minutes=bb),
        buffer_after=timedelta(minutes=ba),
    )


def _compute(
    *,
    day: date = date(2026, 12, 9),
    now: datetime = datetime(2026, 12, 1, tzinfo=UTC),
    service: Service | None = None,
    open_intervals: list[tuple[time, time]] | None = None,
    blocked: list[TimeRange] | None = None,
    grid: int = 30,
    min_notice_min: int = 0,
    max_advance_days: int = 365,
    allow_same_day: bool = True,
    tz: ZoneInfo = NY,
) -> list[TimeRange]:
    return compute_slots_for_staff(
        day=day,
        tz=tz,
        now=now,
        service=service or _svc(),
        open_intervals_local=open_intervals or [(time(9, 0), time(11, 0))],
        blocked_footprints=blocked or [],
        grid_minutes=grid,
        min_notice=timedelta(minutes=min_notice_min),
        max_advance_days=max_advance_days,
        allow_same_day=allow_same_day,
    )


def _local(day: date, h: int, m: int, tz: ZoneInfo = NY) -> datetime:
    return datetime(day.year, day.month, day.day, h, m, tzinfo=tz).astimezone(UTC)


def test_basic_grid() -> None:
    slots = _compute()
    starts = [s.start for s in slots]
    d = date(2026, 12, 9)
    assert starts == [_local(d, 9, 0), _local(d, 9, 30), _local(d, 10, 0), _local(d, 10, 30)]


def test_half_open_back_to_back_allowed_overlap_rejected() -> None:
    d = date(2026, 12, 9)
    # Existing 9:30-10:00 booking (no buffers) blocks 9:30 but not 10:00.
    blocked = [TimeRange(_local(d, 9, 30), _local(d, 10, 0))]
    starts = [s.start for s in _compute(blocked=blocked)]
    assert _local(d, 9, 30) not in starts  # would overlap
    assert _local(d, 10, 0) in starts  # back-to-back is fine (half-open)
    assert _local(d, 9, 0) in starts


def test_buffers_block_adjacent_slots() -> None:
    d = date(2026, 12, 9)
    # A 30-min service with 15-min buffers each side. An existing footprint at
    # 9:30-10:00 means a new 15-min-buffered candidate at 10:00 is blocked
    # (its before-buffer reaches back to 9:45, overlapping).
    blocked = [TimeRange(_local(d, 9, 30), _local(d, 10, 0))]
    starts = [s.start for s in _compute(service=_svc(bb=15, ba=15), blocked=blocked)]
    assert _local(d, 10, 0) not in starts
    assert _local(d, 10, 30) in starts  # far enough that buffers clear


def test_min_notice_filters_near_term() -> None:
    d = date(2026, 12, 9)
    now = _local(d, 9, 15)  # 9:15 local on the same day
    starts = [s.start for s in _compute(now=now, min_notice_min=60, allow_same_day=True)]
    # earliest = 10:15, so 9:00/9:30/10:00 drop, 10:30 remains.
    assert starts == [_local(d, 10, 30)]


def test_same_day_disallowed() -> None:
    d = date(2026, 12, 9)
    now = _local(d, 7, 0)
    assert _compute(now=now, allow_same_day=False) == []


def test_max_advance_filters_far_future() -> None:
    now = datetime(2026, 12, 1, tzinfo=UTC)
    # day is 60 days out but max advance is 7 days -> nothing bookable.
    assert _compute(day=date(2027, 1, 30), now=now, max_advance_days=7) == []


def test_dst_spring_forward_loses_an_hour() -> None:
    # 2026-03-08 is the US spring-forward day (02:00 -> 03:00).
    open_ = [(time(0, 0), time(6, 0))]
    spring = _compute(
        day=date(2026, 3, 8),
        now=datetime(2026, 3, 1, tzinfo=UTC),
        service=_svc(60),
        open_intervals=open_,
        grid=60,
    )
    normal = _compute(
        day=date(2026, 3, 15),
        now=datetime(2026, 3, 1, tzinfo=UTC),
        service=_svc(60),
        open_intervals=open_,
        grid=60,
    )
    assert len(spring) == 5
    assert len(normal) == 6


def test_dst_fall_back_gains_an_hour() -> None:
    # 2026-11-01 is the US fall-back day (02:00 -> 01:00).
    open_ = [(time(0, 0), time(6, 0))]
    fall = _compute(
        day=date(2026, 11, 1),
        now=datetime(2026, 10, 1, tzinfo=UTC),
        service=_svc(60),
        open_intervals=open_,
        grid=60,
    )
    normal = _compute(
        day=date(2026, 11, 8),
        now=datetime(2026, 10, 1, tzinfo=UTC),
        service=_svc(60),
        open_intervals=open_,
        grid=60,
    )
    assert len(fall) == 7
    assert len(normal) == 6


def test_timezone_is_business_not_server() -> None:
    # Karachi business: 9:00 local = 04:00 UTC (UTC+5, no DST).
    kar = ZoneInfo("Asia/Karachi")
    slots = _compute(open_intervals=[(time(9, 0), time(9, 30))], grid=30, tz=kar)
    assert slots[0].start == datetime(2026, 12, 9, 4, 0, tzinfo=UTC)


def test_spread_across_day_picks_endpoints_and_middle() -> None:
    d = date(2026, 12, 9)
    slots = [
        TimeRange(
            _local(d, 9, 0) + timedelta(minutes=30 * i),
            _local(d, 9, 30) + timedelta(minutes=30 * i),
        )
        for i in range(8)
    ]
    picked = spread_across_day(slots, limit=3)
    assert len(picked) == 3
    assert picked[0] == slots[0] and picked[-1] == slots[-1]
