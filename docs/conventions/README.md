# Conventions

Engineering standards for this voice agent. Each file is the full reference for its area. The root
[AGENTS.md](../../AGENTS.md) has the non-negotiables and repo layout.

| Doc | Covers |
|---|---|
| [coding-standards.md](coding-standards.md) | Python style, typing, async rules, immutability, errors, config, logging |
| [voice-agent.md](voice-agent.md) | Session lifecycle, latency budget, turn-taking, interruptions, spoken output, confirmations, handoff, call end |
| [prompts.md](prompts.md) | System prompt structure, voice-specific prompt rules, templating, tool descriptions, versioning |
| [providers.md](providers.md) | `get_llm` / `get_stt` / `get_tts` / `get_vad` / `get_embedder` factories, config, fallbacks |
| [tools-and-services.md](tools-and-services.md) | Function-tool design, layering (tool → service → repository/integration), tool results and errors |
| [scheduling.md](scheduling.md) | Time zones, slot computation, double-booking prevention, calendar integrations, sync |
| [rag.md](rag.md) | Ingestion endpoint and pipeline, chunking, embeddings, pgvector, retrieval at call time |
| [api-design.md](api-design.md) | HTTP surface: envelopes, status codes, ingestion jobs, webhooks, tokens |
| [db-design.md](db-design.md) | PostgreSQL schema design, queries, indexes, safe migrations, pitfalls (generic) |
| [testing-practices.md](testing-practices.md) | pytest patterns, agent behaviour tests, evals, integration tests |
| [security-and-privacy.md](security-and-privacy.md) | Caller verification, PII, recordings, secrets, prompt injection, webhook signing |
| [observability.md](observability.md) | Per-call logging, latency metrics, transcripts, cost tracking |

## What is different from a traditional backend

A traditional request lasts milliseconds and has a typed client. A call lasts minutes, the "client"
is a person speaking, and the "parser" is an LLM. So in this repo:

- **Latency is a feature.** More than about 1 s of silence feels broken. Every layer has a time budget.
- **Input is probabilistic.** Names, emails, dates and numbers come through STT and can be wrong.
  Confirm them before writing anything.
- **Output is audio.** Markdown, lists, URLs and raw ISO timestamps are bugs.
- **State is per call and in memory.** It must be written down at call end.
- **Behaviour is tested with conversations,** not just with function calls.
