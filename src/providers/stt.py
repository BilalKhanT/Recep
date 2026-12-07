"""STT factory (Soniox). Keyword boosting is fed via the Soniox ``context``.

Business-specific vocabulary (service names, staff names) improves recognition
of the terms that matter, which STT otherwise gets wrong (voice-agent.md).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from livekit.agents import stt as stt_base
from livekit.plugins import soniox

from src.config import get_settings
from src.providers.config import STTConfig, stt_config


def _build_soniox(cfg: STTConfig, keywords: Sequence[str]) -> stt_base.STT:
    # Soniox accepts a plain string context; join business terms so they are
    # boosted. Empty -> no context.
    context = ", ".join(keywords) if keywords else None
    return soniox.STT(
        api_key=cfg.api_key,
        params=soniox.STTOptions(
            model=cfg.model,
            language_hints=[cfg.language],
            context=context,
        ),
    )


_REGISTRY: dict[str, Callable[[STTConfig, Sequence[str]], stt_base.STT]] = {
    "soniox": _build_soniox,
}


def get_stt(cfg: STTConfig | None = None, *, keywords: Sequence[str] = ()) -> stt_base.STT:
    cfg = cfg or stt_config(get_settings())
    try:
        build = _REGISTRY[cfg.provider]
    except KeyError:
        raise ValueError(
            f"unknown STT provider {cfg.provider!r}; valid: {sorted(_REGISTRY)}"
        ) from None
    return build(cfg, keywords)
