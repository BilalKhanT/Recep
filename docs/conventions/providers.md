# Providers

All model vendors (STT, LLM, TTS, VAD, turn detection, embeddings) are created in one module,
`src/providers/`, through factory functions. The rest of the code never imports a vendor plugin.

## When to Activate

- Adding or switching a model or vendor
- Adding fallback, timeouts or per-tenant model overrides
- Anything that constructs an STT/LLM/TTS/embedding object

## Shape

```
src/providers/
  __init__.py      # re-exports get_llm, get_stt, get_tts, get_vad, get_turn_detector, get_embedder
  llm.py
  stt.py
  tts.py
  vad.py
  embeddings.py
  config.py        # ProviderConfig models (Pydantic)
```

```python
def get_llm(cfg: LLMConfig | None = None) -> llm.LLM: ...
def get_stt(cfg: STTConfig | None = None, *, keywords: Sequence[str] = ()) -> stt.STT: ...
def get_tts(cfg: TTSConfig | None = None) -> tts.TTS: ...
def get_vad() -> vad.VAD: ...  # loaded once in prewarm
def get_turn_detector() -> TurnDetector: ...
def get_embedder(cfg: EmbeddingConfig | None = None) -> Embedder: ...  # our own protocol
```

## Rules

- **The factory is the only place vendor SDKs or plugins are imported.** Agents, tools, services
  and RAG take the returned objects or the `Embedder` protocol. Switching vendors is a config change
  plus at most one file.
- Configuration is declarative and comes from `Settings` (env) with optional per-business overrides
  from the DB:

  ```env
  LLM_PROVIDER=openai          LLM_MODEL=gpt-4.1-mini     LLM_TEMPERATURE=0.3
  STT_PROVIDER=deepgram        STT_MODEL=nova-3           STT_LANGUAGE=en
  TTS_PROVIDER=cartesia        TTS_MODEL=sonic-2          TTS_VOICE=<voice-id>
  EMBEDDING_PROVIDER=openai    EMBEDDING_MODEL=text-embedding-3-small
  ```

- Map provider names to constructors in a dict registry, not an `if/elif` chain. An unknown
  provider fails at startup with a clear error, not mid-call.
- Use the framework's `FallbackAdapter` (LLM/STT/TTS) when a second provider is configured. A
  vendor outage then degrades the call instead of dropping it.
- Set explicit timeouts and connection options on every provider. Defaults are tuned for chat, not voice.
- Pass STT keyword boosts (service names, staff names) from business config through `get_stt(keywords=...)`.
- Choose voice-suitable defaults: low-latency models, streaming on, temperature 0.2–0.4 for the
  receptionist LLM.
- Realtime speech-to-speech models are allowed as an alternative `get_realtime_model()`. The rest of
  the agent (tools, prompts, state) must not change when switching between pipeline and realtime mode.

## Embeddings Are Special

- Use the **same embedding model and dimension** for ingestion and retrieval. Store the model name
  and dimension with every chunk (see [rag.md](rag.md)). Changing it means re-embedding, not a hot swap.
- `Embedder` is our own small protocol (`async def embed(texts: list[str]) -> list[list[float]]`)
  because embeddings are used in the API process too, outside LiveKit.

## Testing

- Tests use fake providers (`FakeEmbedder`, scripted LLM where supported) or the real LLM in
  marked eval tests only. Factories accept a config object so tests don't need to touch env vars.
- One smoke test per configured provider checks that construction works with dummy keys, so config
  typos fail in CI.

## Cost and Usage

- Every provider records usage (tokens, audio seconds, characters) through the session metrics
  events. [observability.md](observability.md) turns it into a per-call cost.
