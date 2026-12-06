"""Seed a demo business so the agent has something to load in dev/console mode.

Run once after migrating:

    uv run python -m src.db.seed

Idempotent: upserts on the business slug.
"""

from __future__ import annotations

import asyncio

from sqlalchemy import select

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
                session.add(
                    BusinessRow(
                        slug=DEMO_SLUG,
                        name="Bright Smile Dental",
                        business_type="dental clinic",
                        timezone="America/New_York",
                        phone_e164="+15550100000",
                        agent_name="Alex",
                        greeting=None,
                        prompt_faq=_DEMO_FAQ,
                        policies={},
                    )
                )
                print(f"seeded business {DEMO_SLUG!r}")  # noqa: T201 - CLI script
            else:
                existing.prompt_faq = _DEMO_FAQ
                print(f"updated business {DEMO_SLUG!r}")  # noqa: T201 - CLI script
    finally:
        await db.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
