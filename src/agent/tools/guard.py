"""Shared tool error handling (tools-and-services.md#tool-errors).

Wrap a tool implementation so that:
- domain errors become their speakable text,
- an explicit ``ToolError`` the LLM should hear about propagates,
- any unexpected exception is logged with the call id and turned into a generic
  speakable message that steers toward the fallback — never a silent failure.

Applied *under* ``@function_tool`` (``functools.wraps`` preserves the schema the
LLM sees, verified against the installed framework).
"""

from __future__ import annotations

import functools
from collections.abc import Awaitable, Callable

from livekit.agents import RunContext, ToolError

from src.agent.state import Userdata
from src.observability.logging import get_logger
from src.services.errors import DomainError

logger = get_logger("agent.tools")

_GENERIC = (
    "I'm having trouble with that right now. "
    "I can take a message or pass you to someone if you'd like."
)


def tool_guard[**P](
    fn: Callable[P, Awaitable[str]],
) -> Callable[P, Awaitable[str]]:
    @functools.wraps(fn)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> str:
        ctx = args[0]
        assert isinstance(ctx, RunContext)
        ud: Userdata = ctx.userdata
        ud.record_tool_call(fn.__name__)
        try:
            return await fn(*args, **kwargs)
        except DomainError as e:
            logger.warning("tool_domain_error", tool=fn.__name__, code=e.code)
            return e.speakable
        except ToolError:
            raise
        except Exception as e:  # process-boundary catch: must log, never leak
            logger.error(
                "tool_unexpected_error",
                tool=fn.__name__,
                error=str(e),
                error_type=type(e).__name__,
            )
            return _GENERIC

    return wrapper
