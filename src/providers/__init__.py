"""Provider factories. The only place vendor model SDKs/plugins are imported.

Everything else depends on these factory functions (or the ``Embedder``
protocol). Switching a vendor is a config change plus, at most, this package.
"""

from src.providers.config import (
    EmbeddingConfig,
    LLMConfig,
    STTConfig,
    TTSConfig,
)
from src.providers.embeddings import Embedder, FakeEmbedder, OpenAIEmbedder, get_embedder
from src.providers.llm import get_llm
from src.providers.stt import get_stt
from src.providers.tts import get_tts
from src.providers.turn_detector import get_turn_detector
from src.providers.vad import get_vad

__all__ = [
    "Embedder",
    "EmbeddingConfig",
    "FakeEmbedder",
    "LLMConfig",
    "OpenAIEmbedder",
    "STTConfig",
    "TTSConfig",
    "get_embedder",
    "get_llm",
    "get_stt",
    "get_tts",
    "get_turn_detector",
    "get_vad",
]
