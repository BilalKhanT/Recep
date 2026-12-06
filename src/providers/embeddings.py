"""Embeddings factory.

``Embedder`` is our own small protocol, not a LiveKit type, because embeddings
are used in the API process too (ingestion), outside LiveKit (providers.md).
The same model and dimension must be used for ingestion and retrieval.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol, runtime_checkable

from openai import AsyncOpenAI

from src.config import get_settings
from src.providers.config import EmbeddingConfig, embedding_config


@runtime_checkable
class Embedder(Protocol):
    model: str
    dim: int

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class OpenAIEmbedder:
    def __init__(self, cfg: EmbeddingConfig) -> None:
        self.model = cfg.model
        self.dim = cfg.dim
        self._client = AsyncOpenAI(api_key=cfg.api_key, timeout=10.0)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        resp = await self._client.embeddings.create(model=self.model, input=texts)
        return [item.embedding for item in resp.data]


class FakeEmbedder:
    """Deterministic embeddings for tests and local dev (no network)."""

    def __init__(self, *, model: str = "fake", dim: int = 1536) -> None:
        self.model = model
        self.dim = dim

    async def embed(self, texts: list[str]) -> list[list[float]]:
        # Stable per-text vector so identical text embeds identically.
        return [self._vector(t) for t in texts]

    def _vector(self, text: str) -> list[float]:
        seed = sum(ord(c) for c in text) or 1
        return [((seed * (i + 1)) % 1000) / 1000.0 for i in range(self.dim)]


_REGISTRY: dict[str, Callable[[EmbeddingConfig], Embedder]] = {
    "openai": lambda cfg: OpenAIEmbedder(cfg),
    "fake": lambda cfg: FakeEmbedder(model=cfg.model, dim=cfg.dim),
}


def get_embedder(cfg: EmbeddingConfig | None = None) -> Embedder:
    cfg = cfg or embedding_config(get_settings())
    try:
        build = _REGISTRY[cfg.provider]
    except KeyError:
        raise ValueError(
            f"unknown embedding provider {cfg.provider!r}; valid: {sorted(_REGISTRY)}"
        ) from None
    return build(cfg)
