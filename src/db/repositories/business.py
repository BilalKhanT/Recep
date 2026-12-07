"""Business lookup. Maps ``BusinessRow`` to the frozen ``BusinessConfig``."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import BusinessRow
from src.domain import BusinessConfig, FaqItem


def _to_config(row: BusinessRow) -> BusinessConfig:
    faq = tuple(
        FaqItem(question=str(item.get("question", "")), answer=str(item.get("answer", "")))
        for item in row.prompt_faq
    )
    return BusinessConfig(
        id=row.id,
        slug=row.slug,
        name=row.name,
        business_type=row.business_type,
        timezone=row.timezone,
        agent_name=row.agent_name,
        greeting=row.greeting,
        faq=faq,
        policies=dict(row.policies),
        recording_enabled=row.recording_enabled,
        transcript_enabled=row.transcript_enabled,
        phone_e164=row.phone_e164,
    )


class BusinessRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_slug(self, slug: str) -> BusinessConfig | None:
        row = await self._session.scalar(select(BusinessRow).where(BusinessRow.slug == slug))
        return _to_config(row) if row else None

    async def get_by_phone(self, phone_e164: str) -> BusinessConfig | None:
        row = await self._session.scalar(
            select(BusinessRow).where(BusinessRow.phone_e164 == phone_e164)
        )
        return _to_config(row) if row else None
