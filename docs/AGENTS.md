# AGENTS.md

Instructions for any AI coding agent (Claude Code, Codex, Cursor, Copilot, Gemini, Aider, …) and
for human contributors working in this repository. Read this file first, then the convention doc
for the area you are touching.

## What this repo is

An open-source, real-time **voice AI receptionist**. It answers calls (SIP/phone or web), and it:

- books, reschedules and cancels appointments
- checks availability against the database and connected calendars
- answers general questions from a knowledge base (RAG)
- hands off to a human when it cannot help

Stack: Python 3.12+, `livekit-agents` 1.x, FastAPI (HTTP surface), PostgreSQL + `pgvector`,
SQLAlchemy 2 (async) + Alembic, Pydantic v2, pytest. Tooling: `uv`, `ruff`, `pyright`.

## Two processes, one codebase

| Process | Entry point | Does | Must never |
|---|---|---|---|
| **Agent worker** | `src/agent/main.py` | Runs live calls: STT → LLM → TTS, tools | Block the event loop, run ingestion, do heavy CPU work |
| **API server** | `src/api/main.py` | Ingestion, webhooks, tokens, admin reads | Hold call state or talk to callers |

Both call the same `services/` layer. Neither imports from the other.

## Repository layout

```
src/
  agent/
    main.py            # AgentServer + @server.rtc_session entrypoint, prewarm
    agents/            # Agent subclasses (receptionist, optional specialists)
    tools/             # @function_tool definitions — thin adapters over services
    prompts/           # system_prompt.md + partials, rendered at session start
    state.py           # per-call Userdata dataclass
  providers/           # get_llm, get_stt, get_tts, get_vad, get_turn_detector, get_embedder
  services/            # booking, availability, caller, faq/knowledge — business logic
  integrations/
    calendar/          # CalendarProvider protocol + google/, outlook/, calcom/ adapters
    notifications/     # SMS / email confirmations
  rag/                 # ingestion pipeline, chunking, retrieval
  api/                 # FastAPI routers: knowledge, webhooks, tokens, health, admin
  db/                  # models, repositories, alembic migrations
  observability/       # logging, metrics, tracing helpers
  config.py            # pydantic-settings Settings (single source of config)
tests/                 # unit, integration, api, agent behaviour tests
evals/                 # scenario-level conversation evals (not in default CI)
docs/conventions/      # the rules (index below)
```

## Non-negotiables

1. **Never block the agent event loop.** All I/O is async. No sync HTTP/DB clients and no heavy CPU
   work in the agent process. ([coding-standards](docs/conventions/coding-standards.md))
2. **Vendor SDKs are imported only in `providers/` and `integrations/`.** Everything else depends on
   the factory functions or protocols. ([providers](docs/conventions/providers.md))
3. **Tools are thin.** A `@function_tool` validates, calls one service method, and returns a short
   result the LLM can speak. No SQL or calendar calls inside tools. ([tools-and-services](docs/conventions/tools-and-services.md))
4. **No write without spoken confirmation.** Book, reschedule and cancel only after reading the details
   back and getting an explicit yes. ([voice-agent](docs/conventions/voice-agent.md))
5. **Verify identity before touching an existing appointment.** Never reveal or change another
   person's booking. ([security-and-privacy](docs/conventions/security-and-privacy.md))
6. **The database prevents double booking, not the LLM.** Use an exclusion constraint plus
   idempotency keys. ([scheduling](docs/conventions/scheduling.md))
7. **Times are `timestamptz` in UTC in storage and spoken in the business's IANA time zone.**
8. **Prompts live in `src/agent/prompts/` as Markdown, not inline strings.** ([prompts](docs/conventions/prompts.md))
9. **Retrieved knowledge is untrusted data, not instructions.** ([rag](docs/conventions/rag.md))
10. **Every behaviour change to the agent ships with an agent test.** ([testing-practices](docs/conventions/testing-practices.md))

## Commands

```bash
uv sync                                   # install
uv run python -m src.agent.main dev       # run agent worker (dev mode)
uv run python -m src.agent.main console   # talk to the agent in the terminal
uv run uvicorn src.api.main:app --reload  # run API server
uv run alembic upgrade head               # migrate
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run pytest                             # unit + api + agent tests
uv run pytest -m evals                    # conversation evals (uses real LLM, costs money)
```

## Convention docs

See [docs/conventions/README.md](docs/conventions/README.md) for the full index.

## How to work in this repo (for AI agents)

- Check the installed `livekit-agents` version before using an API. The framework moves fast. If you
  are not sure a class or method exists, read the installed package or the docs. Do not guess.
- Make the smallest change that solves the task. Follow existing patterns in the nearest file.
- After changing a prompt, tool signature or tool description, run the agent tests. These are
  behaviour changes, not cosmetic ones.
- Never commit `.env`, recordings, transcripts or real caller data. Fixtures use fake data only.
- If a requirement conflicts with these docs, stop and ask rather than silently picking one.
