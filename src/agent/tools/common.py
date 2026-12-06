"""Skeleton tool set: take a message, transfer, end the call.

Tools are thin: validate, call one service method, return a short spoken result
(tools-and-services.md). Booking tools arrive in Phase 2.
"""

from __future__ import annotations

from livekit.agents import RunContext, function_tool, get_job_context, llm

from src.agent.state import Userdata
from src.agent.tools.guard import tool_guard
from src.domain import CallOutcome


@function_tool
@tool_guard
async def take_message(
    context: RunContext[Userdata],
    name: str,
    phone: str,
    message: str,
) -> str:
    """Record a message for the business to follow up on.

    Use when the caller wants to book or change an appointment (which you cannot
    do yet), leave information, or be called back.

    Args:
        name: The caller's name, as they said it.
        phone: A callback number in E.164 form, e.g. +15551234567.
        message: A short summary of what the caller needs.
    """
    ud = context.userdata
    await ud.deps.messages.take_message(
        business_id=ud.business.id,
        call_id=ud.call_id,
        caller_phone=ud.caller_phone,
        name=name,
        message=message,
    )
    ud.outcome = CallOutcome.MESSAGE_TAKEN
    return "Thanks, I've got that down and someone will follow up. Is there anything else?"


@function_tool
@tool_guard
async def transfer_to_human(context: RunContext[Userdata], reason: str) -> str:
    """Hand the caller off to a person.

    Use when the caller asks for someone, is frustrated, or needs something you
    cannot help with. A live transfer is not available yet, so this records a
    request for a team member to call back.

    Args:
        reason: A brief reason for the handoff, e.g. "wants to speak to a dentist".
    """
    ud = context.userdata
    await ud.deps.messages.request_transfer(
        business_id=ud.business.id,
        call_id=ud.call_id,
        caller_phone=ud.caller_phone,
        reason=reason,
    )
    ud.outcome = CallOutcome.TRANSFERRED
    return "I'll have a member of the team get back to you as soon as they can."


@function_tool
@tool_guard
async def end_call(context: RunContext[Userdata]) -> str:
    """End the call after saying goodbye.

    Use only once the caller has nothing else and you have already said goodbye.
    """
    ud = context.userdata
    ud.ended_by = "agent"
    # Let the goodbye finish playing before the room closes (voice-agent.md).
    await context.wait_for_playout()
    job = get_job_context(required=False)
    if job is not None:
        job.shutdown(reason="agent ended call")
    return "Goodbye."


SKELETON_TOOLS: list[llm.Tool | llm.Toolset] = [take_message, transfer_to_human, end_call]
