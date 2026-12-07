"""Config loads cleanly and keeps secrets out of reprs."""

from __future__ import annotations

from src.config import AppEnv, Settings


def _settings(**overrides: object) -> Settings:
    # _env_file=None isolates the test from any real .env on disk.
    return Settings(_env_file=None, **overrides)  # type: ignore[call-arg]


def test_defaults_are_dev() -> None:
    s = _settings()
    assert s.app_env is AppEnv.DEV
    assert s.is_prod is False
    assert s.stt_model == "stt-rt-v5"
    assert s.tts_model == "tts-rt-v2"
    assert s.embedding_dim == 1536


def test_prod_flag() -> None:
    assert _settings(app_env="prod").is_prod is True


def test_secrets_are_not_leaked_in_repr() -> None:
    s = _settings(llm_api_key="sk-supersecret")  # type: ignore[arg-type]
    assert "sk-supersecret" not in repr(s)
    assert s.llm_api_key.get_secret_value() == "sk-supersecret"


def test_timeouts_positive() -> None:
    s = _settings()
    assert s.http_timeout_s > 0
    assert s.db_statement_timeout_s > 0
