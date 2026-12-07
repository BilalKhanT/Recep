# Tools and Services

How the LLM reaches business logic. The layering is strict because tools are called by a
probabilistic caller (the LLM) on behalf of an unverified one (the person on the phone).

## When to Activate

- Adding or changing a `@function_tool`
- Adding service, repository or integration methods the agent needs
- Handling errors that should be spoken to the caller

## Layering

```
@function_tool (src/agent/tools/)      ← parses LLM args, checks call state, shapes speech
   └─ Service (src/services/)          ← business rules, transactions, policies
        ├─ Repository (src/db/)        ← SQL only
        └─ Integration (src/integrations/) ← calendar, SMS, email adapters behind protocols
```

- **Tools** know about `RunContext`, `Userdata` and speech. They know nothing about SQL or vendor APIs.
- **Services** know nothing about LiveKit, the LLM or speech. The API process calls the same services.
- **Repositories** return domain objects, never ORM rows, outside `src/db/`.
- Dependencies reach tools through `Userdata` or a small per-process container set up in prewarm.
  No module-level globals with live connections.

## Tool Design

```python
@function_tool
async def propose_booking(
    context: RunContext[Userdata],
    service: str,
    start_time: str,
) -> str:
    """Hold a slot and get the details to read back before booking.

    Use after the caller has chosen a specific time. Does NOT book. Call confirm_pending_action
    only after the caller explicitly says yes.

    Args:
        service: Service name as the caller said it.
        start_time: Local start time in YYYY-MM-DDTHH:MM (business time zone).
    """
    ud = context.userdata
    try:
        proposal = await booking_service.propose(
            business_id=ud.business.id,
            service_name=service,
            local_start=parse_local(start_time, ud.business.tz),
            caller=ud.caller,
            idempotency_key=f"{ud.call_id}:propose:{service}:{start_time}",
        )
    except DomainError as e:
        return speakable_error(e)
    ud.pending = PendingAction.booking(proposal)
    return proposal.read_back()  # "A haircut with Maria on Tuesday the 9th at 3:30 PM, 45 minutes."
```

Rules:

- **One intent per tool.** Good: `find_available_slots`, `propose_booking`, `find_my_appointments`,
  `propose_reschedule`, `propose_cancellation`, `confirm_pending_action`, `search_knowledge_base`,
  `take_message`, `transfer_to_human`, `end_call`. Don't build a generic `manage_appointment(action=...)`.
- **Keep the tool count small** (≤ 10 per agent). Every tool costs prompt tokens and accuracy.
- **Argument types are simple strings, numbers or enums.** Parse and validate inside the tool. The
  LLM will send "3pm", "15:00" and "three". Accept what you reasonably can, and reject the rest with
  a speakable hint.
- **The LLM does not pass IDs it could invent.** Resolve appointments from verified caller context
  (`find_my_appointments` stores candidates in `Userdata`). Later tools take an index or a short
  description, not a raw UUID.
- **Writes go through propose → confirm** (see [voice-agent.md](voice-agent.md#confirmation-before-writes-non-negotiable)).
  `confirm_pending_action` takes no booking details. It commits `userdata.pending`.
- **Check state in code, not only in the prompt.** For example, `propose_cancellation` raises
  `VerificationRequiredError` if `not ud.is_verified`, whatever the LLM believes.
- **Every write is idempotent.** Derive keys from `call_id` + action + target. Services store the key
  with a unique constraint and return the existing result on replay.

## Tool Results

The return value goes back to the LLM, which usually speaks it. Make it easy to say:

```python
# GOOD: short, already in spoken form, includes what to do next
"I have 10 AM, 1:30 PM, or 4 PM on Thursday the 11th. Ask which one they prefer."

# BAD: raw data the LLM must reformat (and may read aloud)
'[{"start":"2026-12-11T05:00:00Z","staff_id":"8f2c..."}, ...]'
```

- Return a short string, or a small dict of speakable fields when the LLM needs to choose among items.
- Always use local time in the business's time zone in results, already formatted for speech.
- Include a hint for the next step when it isn't obvious ("Ask for their name to finish booking").
- Never return PII the caller hasn't proved they own (other people's names or bookings).
- Cap list sizes (three slots, three appointments). Say there are more if needed.

## Tool Errors

- Expected business outcomes (slot taken, no availability, not found) are **normal results**, not
  exceptions: "That time was just taken. The closest options are 4 PM or 4:30 PM."
- Convert `DomainError` to its `speakable` text. For failures the LLM should know are failures,
  raise the framework's `ToolError` with a speakable message.
- Unexpected exceptions are caught by a shared tool decorator that logs with `call_id`, sets a
  generic speakable message ("I'm having trouble with the booking system right now"), and steers
  toward the fallback (take a message or transfer).
- Never let one tool failure end the call silently.

## Services

- Service methods are async, typed and transaction-scoped. One public method is one unit of work.
- Services enforce business policy: booking windows, minimum notice, cancellation cutoff,
  max bookings per caller, allowed services per staff member. The prompt may mention policy, but the
  service decides.
- Services that call integrations use an **outbox** for side effects that can be retried (calendar
  writes, SMS). The caller hears "booked" when the DB commit succeeds. Calendar sync follows. See
  [scheduling.md](scheduling.md#calendar-integrations).
- Services raise domain errors with a `speakable` message written for a caller, not a developer.

## Integrations

- Each external system sits behind a `Protocol` in `src/integrations/<area>/base.py`, with one
  adapter per vendor. Services depend on the protocol.
- Adapters own auth (OAuth refresh), retries, rate limits and mapping vendor errors to `IntegrationError`.
- Every adapter has a fake implementation used by tests and local dev (`FakeCalendar`, `FakeSms`).
