"""One construction smoke test per configured provider.

Catches config typos in CI without any network call: each factory must build
its object with dummy keys (providers.md).
"""

from __future__ import annotations

import pytest
from src.providers import get_embedder, get_llm, get_stt, get_tts
from src.providers.config import EmbeddingConfig, LLMConfig, STTConfig, TTSConfig


def test_llm_groq_builds() -> None:
    obj = get_llm(LLMConfig("groq", "llama-3.3-70b-versatile", 0.3, "dummy"))
    assert type(obj).__name__ == "LLM"


def test_llm_openai_builds() -> None:
    obj = get_llm(LLMConfig("openai", "gpt-4.1-mini", 0.3, "dummy"))
    assert type(obj).__name__ == "LLM"


def test_stt_soniox_builds() -> None:
    obj = get_stt(STTConfig("soniox", "stt-rt-v5", "en", "dummy"), keywords=["Maria"])
    assert type(obj).__name__ == "STT"


def test_tts_soniox_builds() -> None:
    obj = get_tts(TTSConfig("soniox", "tts-rt-v2", "Maya", "en", 1.0, "dummy"))
    assert type(obj).__name__ == "TTS"


def test_fake_embedder_is_deterministic() -> None:
    emb = get_embedder(EmbeddingConfig("fake", "fake", 16, ""))
    import asyncio

    v1 = asyncio.run(emb.embed(["hello"]))
    v2 = asyncio.run(emb.embed(["hello"]))
    assert v1 == v2
    assert len(v1[0]) == 16


@pytest.mark.parametrize("bad", ["deepgram", "", "cartesia"])
def test_unknown_provider_fails_fast(bad: str) -> None:
    with pytest.raises(ValueError, match="unknown LLM provider"):
        get_llm(LLMConfig(bad, "x", 0.1, "x"))
