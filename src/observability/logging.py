"""Structured logging with per-call correlation and PII redaction.

Every call binds a ``call_id`` into the logging context so every line, tool log
and job about that call carries it (observability.md). We never log transcripts,
raw tool arguments containing PII, tokens or secrets.
"""

from __future__ import annotations

import logging
import re
from typing import Any

import structlog

# Phone numbers are the one identifier we sometimes need in logs. Mask them:
# keep the country/area prefix and the last two digits, star the middle.
_PHONE_RE = re.compile(r"(\+?\d{1,4})(\d{3,})(\d{2})")


def mask_phone(phone: str | None) -> str | None:
    """Mask a phone number for logs: ``+15551230123`` -> ``+1555***23``."""

    if not phone:
        return phone
    return _PHONE_RE.sub(lambda m: f"{m.group(1)}***{m.group(3)}", phone)


def configure_logging(*, level: str = "INFO", json_output: bool = False) -> None:
    """Configure structlog once per process. JSON in prod, pretty in dev."""

    shared_processors: list[structlog.typing.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]
    renderer: structlog.typing.Processor = (
        structlog.processors.JSONRenderer()
        if json_output
        else structlog.dev.ConsoleRenderer(colors=True)
    )

    structlog.configure(
        processors=[*shared_processors, renderer],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelNamesMapping()[level]),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """Return a bound structlog logger."""

    return structlog.get_logger(name)


def bind_call_context(*, call_id: str, **extra: Any) -> None:
    """Bind call-scoped fields into the contextvars log context.

    Call once at the agent entrypoint. Phone numbers must be masked by the
    caller before binding — never bind a raw phone number.
    """

    structlog.contextvars.bind_contextvars(call_id=call_id, **extra)


def clear_call_context() -> None:
    """Clear the call-scoped log context (end of call)."""

    structlog.contextvars.clear_contextvars()
