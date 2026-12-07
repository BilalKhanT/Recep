"""Messages and transfer requests.

The skeleton cannot yet do a live SIP transfer (Phase 5) or send a real
notification (later phase), so both a taken message and a transfer request are
captured durably in the outbox for staff follow-up. Nothing the caller leaves
is lost.
"""

from __future__ import annotations

from src.db.engine import Database
from src.db.repositories.outbox import OutboxRepository


class MessageService:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def take_message(
        self,
        *,
        business_id: int,
        call_id: str,
        caller_phone: str | None,
        name: str | None,
        message: str,
    ) -> None:
        async with self._db.session() as session:
            await OutboxRepository(session).enqueue(
                topic="message.received",
                payload={
                    "call_id": call_id,
                    "caller_phone": caller_phone,
                    "name": name,
                    "message": message,
                },
                business_id=business_id,
            )

    async def request_transfer(
        self, *, business_id: int, call_id: str, caller_phone: str | None, reason: str
    ) -> None:
        async with self._db.session() as session:
            await OutboxRepository(session).enqueue(
                topic="transfer.requested",
                payload={
                    "call_id": call_id,
                    "caller_phone": caller_phone,
                    "reason": reason,
                },
                business_id=business_id,
            )
