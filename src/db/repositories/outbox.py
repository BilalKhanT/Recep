"""Transactional outbox writes (scheduling.md / tools-and-services.md).

Side effects that can be retried (notifications, calendar writes) are enqueued
here in the same transaction as the state change, then processed by a worker.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class OutboxRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def enqueue(self, *, topic: str, payload: dict[str, Any], business_id: int | None) -> int:
        row = await self._session.execute(
            text(
                """
                INSERT INTO outbox (business_id, topic, payload)
                VALUES (:business_id, :topic, CAST(:payload AS jsonb))
                RETURNING id
                """
            ),
            {"business_id": business_id, "topic": topic, "payload": _json(payload)},
        )
        return int(row.scalar_one())


def _json(payload: dict[str, Any]) -> str:
    import json

    return json.dumps(payload)
