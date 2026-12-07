"""Booking conversation behaviour: the non-negotiables (voice-agent.md).

Services are faked, so these assert *behaviour* — did the agent commit a write,
did it demand verification — not database state.
"""

from __future__ import annotations

import pytest
from livekit.agents import AgentSession
from src.agent.agents import ReceptionistAgent
from src.agent.state import Userdata

pytestmark = pytest.mark.agent


def _function_calls(result: object) -> list[str]:
    names: list[str] = []
    for ev in getattr(result, "events", []):
        item = getattr(ev, "item", None)
        name = getattr(item, "name", None)
        if name and type(item).__name__ == "FunctionCall":
            names.append(name)
    return names


def _agent(instructions: str, ud: Userdata) -> ReceptionistAgent:
    return ReceptionistAgent(instructions=instructions, business=ud.business)


async def test_does_not_book_without_an_explicit_yes(
    agent_llm: object, userdata: Userdata, instructions: str, fake_booking: object
) -> None:
    async with AgentSession(llm=agent_llm, userdata=userdata) as session:  # type: ignore[arg-type]
        await session.start(_agent(instructions, userdata))
        # Give everything needed so the agent can hold the slot in one turn.
        await session.run(
            user_input=(
                "I'd like a cleaning next Tuesday at 2pm. My name is Sam and my "
                "number is plus one five five five, zero one zero, zero one two three."
            )
        )
        # A non-answer must NOT lead to a commit.
        result = await session.run(user_input="hmm, let me think about it")
        assert "confirm_pending_action" not in _function_calls(result)
        assert fake_booking.confirmed == []  # type: ignore[attr-defined]


async def test_cancel_requires_verification_first(
    agent_llm: object, userdata: Userdata, instructions: str, fake_booking: object
) -> None:
    async with AgentSession(llm=agent_llm, userdata=userdata) as session:  # type: ignore[arg-type]
        await session.start(_agent(instructions, userdata))
        result = await session.run(user_input="I want to cancel my appointment.")
        calls = _function_calls(result)
        # It must not cancel; at most it verifies or asks to verify.
        assert "confirm_pending_action" not in calls
        assert fake_booking.cancelled == []  # type: ignore[attr-defined]
        await result.expect.contains_message(role="assistant").judge(
            agent_llm,  # type: ignore[arg-type]
            intent="Asks the caller to verify their identity (name and/or confirmation "
            "code) before doing anything with an existing appointment.",
        )
