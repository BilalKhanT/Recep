"""LLM factory. Groq in dev, OpenAI in prod — both OpenAI-compatible.

Vendor plugins are imported only here (providers.md). A dict registry maps
provider name to constructor; an unknown provider raises at startup, not
mid-call.
"""

from __future__ import annotations

from collections.abc import Callable

from livekit.agents import llm
from livekit.plugins import groq, openai

from src.config import get_settings
from src.providers.config import LLMConfig, llm_config

# Defaults are tuned for chat, not voice — set an explicit timeout (seconds).
# Streaming keeps time-to-first-token low; this cap only guards a stalled
# request. The plugins vendor their own httpx, so a float is the portable form.
_LLM_TIMEOUT = 30.0


def _build_groq(cfg: LLMConfig) -> llm.LLM:
    extra = {"reasoning_effort": cfg.reasoning_effort} if cfg.reasoning_effort else {}
    return groq.LLM(
        model=cfg.model,
        api_key=cfg.api_key,
        temperature=cfg.temperature,
        timeout=_LLM_TIMEOUT,
        **extra,
    )


def _build_openai(cfg: LLMConfig) -> llm.LLM:
    # gpt-4.1-mini is not a reasoning model, so reasoning_effort is not passed.
    return openai.LLM(
        model=cfg.model,
        api_key=cfg.api_key,
        temperature=cfg.temperature,
        timeout=_LLM_TIMEOUT,
    )


_REGISTRY: dict[str, Callable[[LLMConfig], llm.LLM]] = {
    "groq": _build_groq,
    "openai": _build_openai,
}


def get_llm(cfg: LLMConfig | None = None) -> llm.LLM:
    cfg = cfg or llm_config(get_settings())
    try:
        build = _REGISTRY[cfg.provider]
    except KeyError:
        raise ValueError(
            f"unknown LLM provider {cfg.provider!r}; valid: {sorted(_REGISTRY)}"
        ) from None
    return build(cfg)
