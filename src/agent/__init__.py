"""Agent worker: runs live calls (STT -> LLM -> TTS, tools).

Never blocks the event loop, never runs ingestion or heavy CPU work
(AGENTS.md).
"""
