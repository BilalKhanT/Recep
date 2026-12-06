"""Load Markdown prompts and render them with strict templating.

Prompts are Markdown files, not Python string literals (prompts.md). Rendering
is strict: a missing variable is an error, never a silently empty string. The
current date, weekday and time zone are injected every session so the LLM can
resolve "tomorrow" and "next Tuesday".
"""

from __future__ import annotations

import dataclasses
import re
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from src.domain import BusinessConfig, Caller, FaqItem

_PROMPTS_DIR = Path(__file__).parent
_PARTIALS_DIR = _PROMPTS_DIR / "partials"
_VERSION_RE = re.compile(r"<!--\s*version:\s*([^\s]+)\s*-->")


@dataclass(frozen=True, slots=True)
class PromptContext:
    """Every variable the system prompt template needs.

    The field names match the ``{placeholders}`` in ``system_prompt.md``.
    Because it is a plain mapping, a template placeholder with no matching
    field raises ``KeyError`` at render time — the strictness we want.
    """

    agent_name: str
    business_name: str
    business_type: str
    business_timezone: str
    today_spoken: str
    today_iso: str
    now_spoken: str
    caller_context: str
    faq_block: str
    voice_rules: str
    escalation: str


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _strip_version(text: str) -> tuple[str, str | None]:
    """Return (body_without_version_line, version)."""

    match = _VERSION_RE.search(text)
    version = match.group(1) if match else None
    body = _VERSION_RE.sub("", text, count=1).lstrip("\n")
    return body, version


@lru_cache(maxsize=1)
def _load_template() -> tuple[str, str | None]:
    return _strip_version(_read(_PROMPTS_DIR / "system_prompt.md"))


@lru_cache(maxsize=8)
def _load_partial(name: str) -> str:
    body, _ = _strip_version(_read(_PARTIALS_DIR / f"{name}.md"))
    return body.strip()


def system_prompt_version() -> str:
    """Version string from the template front-matter, logged on every call."""

    _, version = _load_template()
    return version or "unknown"


def build_faq_block(faq: tuple[FaqItem, ...]) -> str:
    """Render the small prompt-embedded FAQ (rag.md "small knowledge" path)."""

    if not faq:
        return "No specific information has been provided for this business yet."
    return "\n".join(f"- {item.question} {item.answer}" for item in faq)


def build_caller_context(caller: Caller | None) -> str:
    """One line describing who is calling, for the Context section."""

    if caller is None or caller.name is None:
        return "New caller."
    return f"Returning caller: {caller.name}."


def _spoken_date(dt: datetime) -> str:
    # e.g. "Tuesday the 9th of December". Ordinal built by hand (no deps).
    day = dt.day
    suffix = "th" if 11 <= day % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
    return f"{dt:%A} the {day}{suffix} of {dt:%B}"


def _spoken_time(dt: datetime) -> str:
    # e.g. "3:30 in the afternoon".
    hour12 = dt.hour % 12 or 12
    minute = f":{dt.minute:02d}" if dt.minute else ""
    part = (
        "in the morning"
        if dt.hour < 12
        else "in the afternoon"
        if dt.hour < 18
        else "in the evening"
    )
    return f"{hour12}{minute} {part}"


def context_from_business(
    business: BusinessConfig, *, now: datetime, caller: Caller | None = None
) -> PromptContext:
    """Build a ``PromptContext`` from live call data.

    ``now`` must be timezone-aware; it is converted to the business time zone
    for the spoken forms (scheduling.md: resolve relative dates in the business
    tz, never the server's).
    """

    tz: ZoneInfo = business.tz
    local = now.astimezone(tz)
    return PromptContext(
        agent_name=business.agent_name,
        business_name=business.name,
        business_type=business.business_type,
        business_timezone=business.timezone,
        today_spoken=_spoken_date(local),
        today_iso=local.date().isoformat(),
        now_spoken=_spoken_time(local),
        caller_context=build_caller_context(caller),
        faq_block=build_faq_block(business.faq),
        voice_rules=_load_partial("voice_rules"),
        escalation=_load_partial("escalation"),
    )


def render_system_prompt(ctx: PromptContext) -> str:
    """Render the system prompt. Raises ``KeyError`` on any missing variable."""

    template, _ = _load_template()
    return template.format_map(_StrictMap(dataclasses.asdict(ctx)))


class _StrictMap(dict[str, object]):
    """A mapping that raises a clear error when a placeholder has no value."""

    def __missing__(self, key: str) -> object:  # pragma: no cover - defensive
        raise KeyError(f"prompt template references undefined variable {{{key}}}")
