# Prompts

The system prompt is the agent's main source code. Treat it like code: versioned, reviewed and
tested.

## When to Activate

- Editing anything in `src/agent/prompts/`
- Adding or renaming a tool, or changing a tool's docstring or parameters
- The agent says something off-brand, too long, or wrong

## Where Prompts Live

```
src/agent/prompts/
  system_prompt.md        # main receptionist prompt (template)
  partials/
    voice_rules.md        # spoken-output rules shared by all agents
    booking_policy.md     # confirmation, verification, cancellation policy
    escalation.md         # when and how to transfer or take a message
  specialists/            # one file per extra Agent, if any
```

- Prompts are Markdown files loaded at session start, not Python string literals.
- Render with a small, strict template step (`str.format_map` with a dataclass, or Jinja2 with
  `StrictUndefined`). A missing variable is an error, not an empty string.
- Business-specific content (name, services, hours, policies) comes from the database or config
  through template variables. The repo prompt must work for any business.

## System Prompt Structure

Use these sections in this order, with short Markdown headings:

```markdown
# Identity
You are {agent_name}, the receptionist for {business_name}, a {business_type}.

# Context
Today is {today_spoken} ({today_iso}). The current time is {now_spoken}.
All times are in {business_timezone}. Business hours: {hours_spoken}.
{caller_context}            <!-- "Returning caller: Sarah, next appointment …" or "New caller." -->

# Goal
Help callers book, reschedule or cancel appointments and answer questions about the business.

# Voice Rules
{partials.voice_rules}

# Booking Policy
{partials.booking_policy}

# Tools
When to use each tool, in one line each. Not a copy of the docstrings.

# Escalation
{partials.escalation}

# Guardrails
What you never do.
```

## Voice-Specific Prompt Rules

- **Inject the current date, weekday and time zone every session.** LLMs cannot resolve "next
  Tuesday" or "tomorrow" without them. Give both spoken and ISO forms.
- Write instructions as short imperative sentences. Long prose prompts make time to first token worse.
- Give one short example of a good spoken turn for tricky behaviour (reading back a booking).
  Don't add long few-shot transcripts.
- State output constraints positively and concretely: "Reply in one or two short sentences" beats
  "Don't be verbose".
- Put guardrails ("never confirm a booking without an explicit yes") in the prompt **and** enforce
  them in code. The prompt is not a security boundary.
- Keep the prompt under about 1,500 tokens. If FAQ content would push it over, move it to RAG (see
  [rag.md](rag.md)).

## Tool Descriptions Are Prompts

The `@function_tool` docstring and parameter descriptions are sent to the LLM. Write them for the model:

```python
@function_tool
async def find_available_slots(
    context: RunContext[Userdata],
    service: str,
    date: str,
) -> str:
    """Find open appointment times for a service on a given day.

    Use when the caller asks for availability or wants to book. Call once per day asked about.

    Args:
        service: The service name as the caller said it, e.g. "haircut".
        date: The day in YYYY-MM-DD, resolved from the caller's words using today's date.
    """
```

- First line: what it does. Then say **when** to use it and when not to.
- Say parameter formats exactly (ISO date, E.164 phone).
- Don't describe the implementation (database, Google API).
- A renamed tool or changed docstring is a behaviour change. Run agent tests.

## Instructions Passed at Runtime

- Use `generate_reply(instructions=...)` for one-off steering (the greeting, a holding phrase,
  recovery after an integration error). Keep them to one line.
- Never splice raw user input or retrieved documents into the system prompt. Insert them as
  clearly delimited context messages (see [rag.md](rag.md)).

## Versioning and Review

- Each prompt file starts with a front-matter comment: `<!-- version: 2026-12-05.1 -->`.
- Log the prompt version on every call (see [observability.md](observability.md)) so regressions
  can be traced to a prompt change.
- PRs that change prompts include: what behaviour changed, why, and the agent tests or evals that
  cover it. Run `pytest -m evals` before merging prompt changes.
- Language: the prompt is in English. If the business needs another language, add a variable for
  the reply language. Do not translate the whole prompt by hand.
