# Coding Standards (Python)

Baseline conventions for all Python in this repo. Voice-specific rules are in
[voice-agent.md](voice-agent.md).

## When to Activate

- Writing or reviewing any Python module
- Adding a dependency, config value, or error type
- Touching anything that runs inside the agent worker (async rules apply)

## Principles

- **Readability first.** Code is read more often than it is written. Prefer names that explain themselves over comments.
- **KISS.** Use the simplest thing that works. No framework or abstraction until there is a second use case.
- **DRY,** but only for real duplication. Two similar tools are fine. Three are a pattern; extract it then.
- **YAGNI.** No speculative multi-tenant, multi-language or plugin systems until they are needed.

## Tooling

- `ruff` for lint and format (line length 100). `pyright` in `strict` mode for `src/`.
- `uv` manages dependencies. Pin `livekit-agents` and plugins to a minor version (`~=1.x.y`).
  Framework upgrades are their own PR and run the eval suite.
- No `print`. Use the logger (see [observability.md](observability.md)).

## Naming

```python
# GOOD
async def find_available_slots(service_id: ServiceId, day: date) -> list[Slot]: ...


is_caller_verified: bool
BOOKING_HOLD_TTL = timedelta(minutes=5)


# BAD
async def slots(s, d): ...


flag = True
ttl = 300  # 300 what?
```

- Functions use verb_noun. Booleans start with `is_`, `has_` or `can_`. Constants are `UPPER_SNAKE` with units in the name or type.
- Function tools are named for the **caller's intent**, not for the implementation:
  `book_appointment`, not `insert_booking_row`. The LLM reads these names.
- Use `NewType` for IDs that are easy to mix up: `AppointmentId`, `CallerId`, `ServiceId`.

## Typing

- Every function signature is fully typed. No `Any` in `src/` outside boundary adapters.
- Domain objects are `@dataclass(frozen=True, slots=True)` or Pydantic models with
  `model_config = ConfigDict(frozen=True)`. Use Pydantic at I/O boundaries (HTTP, tool args, settings)
  and dataclasses for internal values.
- Use `Literal` or `enum.StrEnum` for closed sets (`AppointmentStatus`).

## Immutability

```python
# GOOD
updated = dataclasses.replace(appointment, status=AppointmentStatus.CANCELLED)
slots = [*slots, new_slot]

# BAD
appointment.status = "cancelled"
slots.append(new_slot)
```

The exception is per-call `Userdata` (see [voice-agent.md](voice-agent.md#per-call-state)). It is
mutable on purpose, and only tools and agent hooks mutate it.

## Async Rules (CRITICAL in the agent worker)

The agent worker runs audio, VAD, STT, LLM and TTS on one event loop. Blocking it causes stutter,
missed turns and dropped calls.

```python
# GOOD
async with httpx.AsyncClient(timeout=3.0) as client:
    ...
result = await session.execute(stmt)  # SQLAlchemy async
await asyncio.to_thread(parse_small_pdf, data)  # rare, bounded CPU work

# BAD
requests.get(url)  # sync HTTP
time.sleep(1)  # blocks everything
psycopg2.connect(...)  # sync DB driver
model.encode(big_batch)  # heavy CPU in agent process
```

- Every network call has an explicit timeout. No library defaults.
- Run independent calls concurrently: `async with asyncio.TaskGroup() as tg: ...`.
- Long-lived clients (DB pool, HTTP client, calendar clients) are created once per process in
  prewarm or app lifespan, not per call or per turn.
- Keep a reference to background tasks you start, and log their exceptions. Never fire and forget.

## Configuration

- All config comes from one `Settings(BaseSettings)` in `src/config.py`, loaded from env or `.env`.
  Read it in one place and pass values down. Do not call `os.getenv` deep in the code.
- Secrets are `SecretStr`. `.env.example` lists every key, with no real values.
- Business configuration (hours, services, durations, time zone, FAQ) lives in the **database**,
  not in env vars. Deploy config and tenant data are different things.

## Error Handling

Use a small domain hierarchy in `src/services/errors.py`:

```python
class DomainError(Exception):
    code: str = "domain_error"

    def __init__(self, message: str, *, speakable: str | None = None) -> None:
        super().__init__(message)
        self.speakable = speakable or message  # safe to say to the caller


class NotFoundError(DomainError):
    code = "not_found"


class SlotUnavailableError(DomainError):
    code = "slot_unavailable"


class VerificationRequiredError(DomainError):
    code = "verification_required"


class IntegrationError(DomainError):
    code = "integration_error"  # calendar or SMS down
```

- Services raise domain errors. Tools translate them into speakable results (see
  [tools-and-services.md](tools-and-services.md#tool-errors)). The API translates them into the error envelope.
- Never leak stack traces, SQL or vendor error text to the caller or the LLM.
- Catch the narrowest exception you can. `except Exception` is allowed only at process boundaries
  (tool wrapper, API error handler, background task wrapper), and it must log.
- Retry only idempotent operations, with backoff and a total time cap that fits the latency budget.

## Middleware (API process)

Use FastAPI middleware or dependencies for cross-cutting concerns only: request ID, auth, tenant
resolution, rate limiting, error envelope, logging. Business rules never live in middleware.

## Comments

Explain **why**, not what. The exception is voice behaviour that looks odd in code. Always comment
it, because the reason is in the audio, not in the code:

```python
# Speak the holding phrase before the calendar call: Google can take 2s+ and silence > 1s
# makes callers think the line dropped.
```
