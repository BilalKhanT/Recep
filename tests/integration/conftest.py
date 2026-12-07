"""Integration-test harness: real Postgres, booking services, seeded demo data.

Skips when no database is reachable. Each test starts from a clean appointments
table for the demo business (testing-practices.md).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

import pytest
from sqlalchemy import text
from src.config import get_settings
from src.db.engine import Database
from src.db.repositories import CallersRepository
from src.db.seed import seed
from src.domain import BusinessConfig, Caller
from src.services.availability import AvailabilityService
from src.services.booking import BookingService, VerificationService
from src.services.business import BusinessService


@dataclass
class BookingEnv:
    db: Database
    business: BusinessConfig
    availability: AvailabilityService
    booking: BookingService
    verification: VerificationService

    def next_weekday_at(self, hour: int = 10, *, days_ahead: int = 7) -> datetime:
        base = datetime.now(self.business.tz) + timedelta(days=days_ahead)
        while base.weekday() >= 5:  # roll to Monday-Friday
            base += timedelta(days=1)
        return base.replace(hour=hour, minute=0, second=0, microsecond=0)

    async def make_caller(self, name: str = "Sam", phone: str = "+15550100123") -> Caller:
        async with self.db.session() as session:
            return await CallersRepository(session).get_or_create(self.business.id, phone, name)


@pytest.fixture
async def env() -> BookingEnv:
    settings = get_settings()
    db = Database(settings.test_database_url or settings.database_url)
    try:
        await db.ping()
    except Exception:
        pytest.skip("no database available (set TEST_DATABASE_URL or run docker compose up -d db)")

    await seed()  # idempotent: ensures the demo business, staff, services, hours
    business = await BusinessService(db).get_by_slug("bright-smile")

    async with db.session() as session:
        await session.execute(
            text("DELETE FROM appointments WHERE business_id = :bid"), {"bid": business.id}
        )

    availability = AvailabilityService(db)
    return BookingEnv(
        db=db,
        business=business,
        availability=availability,
        booking=BookingService(db, availability),
        verification=VerificationService(db),
    )
