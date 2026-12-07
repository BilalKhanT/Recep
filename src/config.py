"""Single source of deployment configuration.

Everything that comes from the environment is read here, once, into one
``Settings`` object. The rest of the code receives values or sub-config objects
and never calls ``os.getenv`` (coding-standards.md).

Business/tenant configuration (hours, services, time zone, FAQ) lives in the
database, not here. This file is only deploy config.
"""

from __future__ import annotations

import enum
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppEnv(enum.StrEnum):
    DEV = "dev"
    PROD = "prod"


class Settings(BaseSettings):
    """Deploy configuration, loaded from the environment or a local ``.env``."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    # --- Deployment mode ---------------------------------------------------
    app_env: AppEnv = AppEnv.DEV
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_json: bool = False

    # --- LiveKit -----------------------------------------------------------
    livekit_url: str = "ws://localhost:7880"
    livekit_api_key: SecretStr = SecretStr("")
    livekit_api_secret: SecretStr = SecretStr("")
    livekit_agent_name: str = "recep-receptionist"

    # --- Soniox (STT + TTS) ------------------------------------------------
    # One Soniox key powers both speech-to-text and text-to-speech.
    stt_api_key: SecretStr = SecretStr("")
    stt_model: str = "stt-rt-v5"
    stt_language: str = "en"
    tts_model: str = "tts-rt-v2"
    tts_voice: str = "Maya"

    # --- LLM (Groq in dev, OpenAI in prod) ---------------------------------
    # Single LLM key; its value is a Groq key in dev and an OpenAI key in prod.
    llm_api_key: SecretStr = SecretStr("")
    llm_model_dev: str = "openai/gpt-oss-120b"  # Groq: strong tool-calling
    llm_model_test: str = "openai/gpt-oss-20b"  # Groq: cheap/fast for agent tests
    llm_model_prod: str = "gpt-4.1-mini"
    llm_temperature: float = 0.3
    # Reasoning models (Groq GPT-OSS) default to heavy chain-of-thought, which
    # hurts voice latency and token budget. Keep it low for a receptionist.
    llm_reasoning_effort: str = "low"

    # --- Embeddings --------------------------------------------------------
    # Embeddings run on OpenAI (Phase 3 / RAG). In prod the LLM key is the
    # OpenAI key and is reused here; dev/RAG uses the fake embedder.
    embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = 1536

    # --- Database ----------------------------------------------------------
    database_url: str = "postgresql+asyncpg://recep:recep@localhost:5432/recep"
    test_database_url: str | None = None

    # --- API admin auth ----------------------------------------------------
    admin_api_key: SecretStr = SecretStr("")

    # Business used for web/console calls until SIP dialed-number routing lands
    # (Phase 5). SIP calls resolve the business by the dialed number instead.
    dev_business_slug: str = "bright-smile"

    # Network timeouts (seconds). Defaults are tuned for the voice latency
    # budget, not library defaults (coding-standards.md: every call has one).
    http_timeout_s: float = Field(default=3.0, gt=0)
    db_statement_timeout_s: float = Field(default=5.0, gt=0)

    @property
    def is_prod(self) -> bool:
        return self.app_env is AppEnv.PROD


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings. Cached so the ``.env`` is read once."""

    return Settings()
