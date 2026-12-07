"""Seed a demo business so the agent has something to load in dev/console mode.

Run once after migrating:

    uv run python -m src.db.seed

Idempotent: upserts on the business slug.
"""

from __future__ import annotations

import asyncio

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import get_settings
from src.db.engine import Database
from src.db.models import BusinessRow

DEMO_SLUG = "bright-smile"

_DEMO_FAQ: list[dict[str, str]] = [
    {
        "question": "What are your hours?",
        "answer": (
            "We're open Monday through Friday, nine in the morning to five in "
            "the afternoon, and closed on weekends."
        ),
    },
    {
        "question": "Where are you located?",
        "answer": (
            "We're at 120 Main Street, and there's free parking in the lot behind the building."
        ),
    },
    {
        "question": "Do you take new patients?",
        "answer": "Yes, we welcome new patients and would be happy to get you booked in.",
    },
    {
        "question": "What insurance do you accept?",
        "answer": (
            "We accept most major dental plans; our front desk can confirm your specific plan."
        ),
    },
]


async def seed() -> None:
    settings = get_settings()
    db = Database(settings.database_url)
    try:
        async with db.session() as session:
            existing = await session.scalar(
                select(BusinessRow).where(BusinessRow.slug == DEMO_SLUG)
            )
            if existing is None:
                row = BusinessRow(
                    slug=DEMO_SLUG,
                    name="Bright Smile Dental",
                    business_type="dental clinic",
                    timezone="America/New_York",
                    phone_e164="+15550100000",
                    agent_name="Alex",
                    greeting=None,
                    prompt_faq=_DEMO_FAQ,
                    policies={"min_notice_hours": 2, "cancellation_cutoff_hours": 24},
                )
                session.add(row)
                await session.flush()
                business_id = row.id
                print(f"seeded business {DEMO_SLUG!r}")  # noqa: T201 - CLI script
            else:
                existing.prompt_faq = _DEMO_FAQ
                business_id = existing.id
                print(f"updated business {DEMO_SLUG!r}")  # noqa: T201 - CLI script

            await _seed_scheduling(session, business_id)
    finally:
        await db.dispose()


async def _seed_scheduling(session: AsyncSession, business_id: int) -> None:
    """Add a staff member, services and weekday hours if none exist yet."""

    has_staff = await session.scalar(
        text("SELECT 1 FROM staff WHERE business_id = :bid LIMIT 1"), {"bid": business_id}
    )
    if has_staff:
        return

    staff_id = await session.scalar(
        text("INSERT INTO staff (business_id, name) VALUES (:bid, 'Maria') RETURNING id"),
        {"bid": business_id},
    )
    for name, duration in (("Cleaning", 30), ("Checkup", 45)):
        service_id = await session.scalar(
            text(
                """
                INSERT INTO services (business_id, name, duration_min)
                VALUES (:bid, :name, :dur) RETURNING id
                """
            ),
            {"bid": business_id, "name": name, "dur": duration},
        )
        await session.execute(
            text("INSERT INTO staff_services (staff_id, service_id) VALUES (:st, :sv)"),
            {"st": staff_id, "sv": service_id},
        )
    # Monday (0) through Friday (4), 9:00 to 17:00, business-wide (staff_id NULL).
    for weekday in range(5):
        await session.execute(
            text(
                """
                INSERT INTO business_hours (business_id, weekday, start_local, end_local)
                VALUES (:bid, :wd, '09:00', '17:00')
                """
            ),
            {"bid": business_id, "wd": weekday},
        )
    print(f"seeded staff/services/hours for business {business_id}")  # noqa: T201 - CLI script


if __name__ == "__main__":
    asyncio.run(seed())
