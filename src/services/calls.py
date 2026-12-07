"""Call-record persistence, invoked from the agent's shutdown callback."""

from __future__ import annotations

from src.db.engine import Database
from src.db.repositories import CallRepository
from src.domain import CallRecord


class CallService:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def persist(self, record: CallRecord) -> None:
        async with self._db.session() as session:
            await CallRepository(session).upsert(record)
