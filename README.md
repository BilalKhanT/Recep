# recep — voice AI receptionist

An open-source, real-time **voice AI receptionist**. It answers calls (SIP/phone or web) and books,
reschedules and cancels appointments, checks availability against the database and connected
calendars, answers general questions from a knowledge base (RAG), and hands off to a human when it
cannot help.

Stack: Python 3.12, `livekit-agents` 1.x, FastAPI, PostgreSQL + `pgvector`, SQLAlchemy 2 (async) +
Alembic, Pydantic v2, pytest. STT **and** TTS run on Soniox; the LLM runs on Groq in dev and OpenAI
in prod. Tooling: `uv`, `ruff`, `pyright`.

> The engineering rules live in [`docs/AGENTS.md`](docs/AGENTS.md) and
> [`docs/conventions/`](docs/conventions/README.md). Read them before changing code.

## Two processes, one codebase

| Process | Entry point | Does |
|---|---|---|
| **Agent worker** | `src/agent/main.py` | Runs live calls: STT → LLM → TTS, tools |
| **API server** | `src/api/main.py` | Ingestion, webhooks, tokens, admin reads |

## Quick start

```bash
uv sync --extra dev                       # install (creates .venv)
docker compose up -d                      # Postgres 16 + pgvector + btree_gist
cp .env.example .env                      # fill LIVEKIT_*, SONIOX_API_KEY, GROQ_API_KEY, OPENAI_API_KEY
uv run alembic upgrade head               # migrate

uv run python -m src.agent.main console   # talk to the agent in the terminal
uv run python -m src.agent.main dev       # run agent worker (connects to LiveKit)
uv run uvicorn src.api.main:app --reload  # run API server
```

## Checks

```bash
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run pytest                             # unit + api + agent tests
uv run pytest -m evals                    # conversation evals (real LLM, costs money)
```

## Status

Early development. Current milestone: **Phase 1 — walking skeleton** (greet, answer prompt-embedded
FAQ, graceful fallback, end call, persist call record; health + token API). Booking, scheduling,
RAG, calendar sync, telephony and observability land in later phases. See the plan for the roadmap.

## Licence

Apache-2.0.
