"""Persisting the per-call record (observability.md)."""

from __future__ import annotations

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import CallRow
from src.domain import CallRecord


class CallRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def upsert(self, record: CallRecord) -> None:
        """Insert or update the call row.

        Idempotent on ``call_id`` so a retried shutdown callback is harmless.
        """

        values: dict[str, object] = {
            "call_id": record.call_id,
            "business_id": record.business_id,
            "channel": record.channel,
            "caller_phone_masked": record.caller_phone_masked,
            "started_at": record.started_at,
            "ended_at": record.ended_at,
            "duration_s": record.duration_s,
            "outcome": record.outcome.value,
            "ended_by": record.ended_by,
            "prompt_version": record.prompt_version,
            "llm_model": record.llm_model,
            "stt_model": record.stt_model,
            "tts_model": record.tts_model,
            "turn_count": record.turn_count,
            "error_code": record.error_code,
        }
        stmt = insert(CallRow).values(**values)
        update_cols = {k: stmt.excluded[k] for k in values if k != "call_id"}
        stmt = stmt.on_conflict_do_update(index_elements=["call_id"], set_=update_cols)
        await self._session.execute(stmt)
