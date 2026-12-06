"""Declarative provider configuration (providers.md).

Config comes from ``Settings`` (env) with optional per-business overrides later.
Factories accept these objects so tests can construct providers without env
vars.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.config import Settings


@dataclass(frozen=True, slots=True)
class LLMConfig:
    provider: str  # "groq" (dev) | "openai" (prod)
    model: str
    temperature: float
    api_key: str
    # Only meaningful for reasoning models (Groq GPT-OSS). None = leave default.
    reasoning_effort: str | None = None


@dataclass(frozen=True, slots=True)
class STTConfig:
    provider: str  # "soniox"
    model: str
    language: str
    api_key: str


@dataclass(frozen=True, slots=True)
class TTSConfig:
    provider: str  # "soniox"
    model: str
    voice: str
    language: str
    speed: float
    api_key: str


@dataclass(frozen=True, slots=True)
class EmbeddingConfig:
    provider: str  # "openai" | "fake"
    model: str
    dim: int
    api_key: str


def llm_config(settings: Settings) -> LLMConfig:
    """Pick the LLM by deployment mode: Groq in dev, OpenAI in prod."""

    if settings.is_prod:
        return LLMConfig(
            provider="openai",
            model=settings.llm_model_prod,
            temperature=settings.llm_temperature,
            api_key=settings.llm_api_key.get_secret_value(),
        )
    return LLMConfig(
        provider="groq",
        model=settings.llm_model_dev,
        temperature=settings.llm_temperature,
        api_key=settings.llm_api_key.get_secret_value(),
        reasoning_effort=settings.llm_reasoning_effort,
    )


def stt_config(settings: Settings) -> STTConfig:
    return STTConfig(
        provider="soniox",
        model=settings.stt_model,
        language=settings.stt_language,
        api_key=settings.stt_api_key.get_secret_value(),
    )


def tts_config(settings: Settings) -> TTSConfig:
    return TTSConfig(
        provider="soniox",
        model=settings.tts_model,
        voice=settings.tts_voice,
        language=settings.stt_language,
        speed=1.0,
        # Soniox TTS uses the same key as STT.
        api_key=settings.stt_api_key.get_secret_value(),
    )


def embedding_config(settings: Settings) -> EmbeddingConfig:
    return EmbeddingConfig(
        provider="openai",
        model=settings.embedding_model,
        dim=settings.embedding_dim,
        # Embeddings run on OpenAI; in prod the LLM key is the OpenAI key.
        api_key=settings.llm_api_key.get_secret_value(),
    )
