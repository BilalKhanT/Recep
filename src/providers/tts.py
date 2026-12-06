"""TTS factory (Soniox). Streaming WebSocket synthesis, voice-tuned defaults."""

from __future__ import annotations

from collections.abc import Callable

from livekit.agents import tts as tts_base
from livekit.plugins import soniox

from src.config import get_settings
from src.providers.config import TTSConfig, tts_config


def _build_soniox(cfg: TTSConfig) -> tts_base.TTS:
    return soniox.TTS(
        api_key=cfg.api_key,
        model=cfg.model,
        voice=cfg.voice,
        language=cfg.language,
        speed=cfg.speed,
    )


_REGISTRY: dict[str, Callable[[TTSConfig], tts_base.TTS]] = {
    "soniox": _build_soniox,
}


def get_tts(cfg: TTSConfig | None = None) -> tts_base.TTS:
    cfg = cfg or tts_config(get_settings())
    try:
        build = _REGISTRY[cfg.provider]
    except KeyError:
        raise ValueError(
            f"unknown TTS provider {cfg.provider!r}; valid: {sorted(_REGISTRY)}"
        ) from None
    return build(cfg)
