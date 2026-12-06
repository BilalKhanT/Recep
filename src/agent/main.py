"""Agent worker entry point.

Wires providers, prompt and state into an ``AgentSession`` for each call. No
business logic or prompt text lives here (voice-agent.md). Expensive per-process
resources (VAD, DB pool, service clients) load once in prewarm.

Run:
    uv run python -m src.agent.main console   # talk in the terminal
    uv run python -m src.agent.main dev       # connect to LiveKit (dev)
    uv run python -m src.agent.main start      # production worker
"""

from __future__ import annotations

from datetime import UTC, datetime

from livekit.agents import AgentServer, AgentSession, JobContext, JobProcess, cli

from src.agent.agents import ReceptionistAgent
from src.agent.deps import AgentDeps, build_deps
from src.agent.prompts import context_from_business, render_system_prompt, system_prompt_version
from src.agent.state import Userdata
from src.config import Settings, get_settings
from src.domain import BusinessConfig, CallOutcome, CallRecord
from src.observability.logging import (
    bind_call_context,
    clear_call_context,
    configure_logging,
    get_logger,
    mask_phone,
)
from src.providers import get_llm, get_stt, get_tts, get_turn_detector, get_vad

logger = get_logger("agent")


def _prewarm(proc: JobProcess) -> None:
    """Load once per worker process, never per call (coding-standards.md)."""

    settings = get_settings()
    configure_logging(level=settings.log_level, json_output=settings.log_json)
    proc.userdata["vad"] = get_vad()
    proc.userdata["deps"] = build_deps(settings)


server = AgentServer(setup_fnc=_prewarm)


async def _resolve_business(ctx: JobContext, deps: AgentDeps, settings: Settings) -> BusinessConfig:
    """Resolve which business this call is for.

    SIP calls will resolve by the dialed number (Phase 5); until then, web and
    console calls use the configured dev business.
    """

    return await deps.business.get_by_slug(settings.dev_business_slug)


@server.rtc_session(agent_name=get_settings().livekit_agent_name)
async def entrypoint(ctx: JobContext) -> None:
    settings = get_settings()
    # Prewarmed resources, with a lazy fallback so console/dev always work.
    deps: AgentDeps = ctx.proc.userdata.get("deps") or build_deps(settings)
    vad = ctx.proc.userdata.get("vad") or get_vad()

    call_id = ctx.room.name
    channel = "web"  # SIP detection lands in Phase 5
    caller_phone: str | None = None

    bind_call_context(call_id=call_id, channel=channel, caller_phone=mask_phone(caller_phone))
    started_at = datetime.now(UTC)

    await ctx.connect()

    business = await _resolve_business(ctx, deps, settings)
    logger.info("call_started", business=business.slug, prompt_version=system_prompt_version())

    userdata = Userdata(
        call_id=call_id,
        business=business,
        started_at=started_at,
        deps=deps,
        channel=channel,
        caller_phone=caller_phone,
    )

    instructions = render_system_prompt(
        context_from_business(business, now=started_at, caller=None)
    )

    session = AgentSession[Userdata](
        stt=get_stt(keywords=business.stt_keywords),
        llm=get_llm(),
        tts=get_tts(),
        vad=vad,
        turn_detection=get_turn_detector(),
        userdata=userdata,
    )

    async def _write_call_record() -> None:
        """Persist the call record. Runs even if the caller hangs up mid-turn."""

        ended_at = datetime.now(UTC)
        outcome = userdata.outcome
        if outcome is CallOutcome.IN_PROGRESS:
            # No explicit outcome set — the caller dropped off.
            outcome = CallOutcome.ABANDONED
        record = CallRecord(
            call_id=call_id,
            channel=channel,
            started_at=started_at,
            outcome=outcome,
            business_id=business.id,
            caller_phone_masked=mask_phone(caller_phone),
            ended_at=ended_at,
            duration_s=int((ended_at - started_at).total_seconds()),
            ended_by=userdata.ended_by,
            prompt_version=system_prompt_version(),
            llm_model=settings.llm_model_prod if settings.is_prod else settings.llm_model_dev,
            stt_model=settings.stt_model,
            tts_model=settings.tts_model,
            turn_count=userdata.turn_count,
        )
        try:
            await deps.calls.persist(record)
            logger.info("call_ended", outcome=outcome.value, ended_by=userdata.ended_by)
        except Exception as e:  # shutdown must never raise
            logger.error("call_record_persist_failed", error=str(e))
        finally:
            clear_call_context()

    ctx.add_shutdown_callback(_write_call_record)

    await session.start(
        agent=ReceptionistAgent(instructions=instructions, business=business),
        room=ctx.room,
    )


if __name__ == "__main__":
    cli.run_app(server)
