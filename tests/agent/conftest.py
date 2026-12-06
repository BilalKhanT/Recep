"""Agent behaviour-test fixtures.

These run the real ``ReceptionistAgent`` in text mode with a cheap LLM and fake
services, so they test conversation behaviour, not the database
(testing-practices.md). They are skipped when no LLM key is configured.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from src.agent.deps import AgentDeps
from src.agent.prompts import context_from_business, render_system_prompt
from src.agent.state import Userdata
from src.config import get_settings
from src.domain import BusinessConfig, CallRecord

from tests.factories import make_business


class _FakeMessageService:
    async def take_message(self, **_: object) -> None:
        return None

    async def request_transfer(self, **_: object) -> None:
        return None


class _FakeCallService:
    async def persist(self, _record: CallRecord) -> None:
        return None


def _has_llm_key() -> bool:
    return bool(get_settings().llm_api_key.get_secret_value())


@pytest.fixture
def agent_llm():  # type: ignore[no-untyped-def]
    if not _has_llm_key():
        pytest.skip("no LLM_API_KEY configured for agent tests")
    from src.providers import get_llm
    from src.providers.config import LLMConfig

    s = get_settings()
    # Cheap, fast model pinned for behaviour tests (testing-practices.md).
    return get_llm(
        LLMConfig(
            provider="groq",
            model=s.llm_model_test,
            temperature=0.0,
            api_key=s.llm_api_key.get_secret_value(),
            reasoning_effort="low",
        )
    )


@pytest.fixture
def business() -> BusinessConfig:
    return make_business()


@pytest.fixture
def userdata(business: BusinessConfig) -> Userdata:
    deps = AgentDeps(
        db=None,  # type: ignore[arg-type]  # behaviour tests never touch the DB
        business=None,  # type: ignore[arg-type]
        calls=_FakeCallService(),  # type: ignore[arg-type]
        messages=_FakeMessageService(),  # type: ignore[arg-type]
    )
    return Userdata(
        call_id="test-call",
        business=business,
        started_at=datetime.now(UTC),
        deps=deps,
        channel="web",
    )


@pytest.fixture
def instructions(business: BusinessConfig) -> str:
    now = datetime(2026, 12, 8, 20, 30, tzinfo=UTC)
    return render_system_prompt(context_from_business(business, now=now, caller=None))
