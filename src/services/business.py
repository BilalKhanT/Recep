"""Business configuration service.

Loads the frozen ``BusinessConfig`` for a call. The agent calls this at call
start (by dialed number for SIP, by slug for web/console); the API calls it for
admin reads.
"""

from __future__ import annotations

from src.db.engine import Database
from src.db.repositories import BusinessRepository
from src.domain import BusinessConfig
from src.services.errors import NotFoundError


class BusinessService:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def get_by_slug(self, slug: str) -> BusinessConfig:
        async with self._db.session() as session:
            config = await BusinessRepository(session).get_by_slug(slug)
        if config is None:
            raise NotFoundError(
                f"business not found for slug {slug!r}",
                speakable="I'm sorry, this line isn't set up correctly.",
            )
        return config

    async def get_by_phone(self, phone_e164: str) -> BusinessConfig:
        async with self._db.session() as session:
            config = await BusinessRepository(session).get_by_phone(phone_e164)
        if config is None:
            raise NotFoundError(
                f"business not found for dialed number {phone_e164!r}",
                speakable="I'm sorry, this line isn't set up correctly.",
            )
        return config
