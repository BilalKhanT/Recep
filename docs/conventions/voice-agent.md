# Voice Agent Design

How the live-call side of the system behaves. This is the doc with no equivalent in a traditional
backend.

## When to Activate

- Changing `src/agent/` (entrypoint, Agent classes, hooks, tools)
- Changing conversation flow, confirmations, handoff or call ending
- Debugging latency, interruptions, or "the agent said something weird"

## Session Lifecycle

```
call arrives → AgentServer dispatches job → entrypoint(ctx)
  → build Userdata (caller phone from SIP attributes, business config)
  → AgentSession(stt, llm, tts, vad, turn detection from providers/)
  → session.start(agent=ReceptionistAgent(...), room=ctx.room)
  → Agent.on_enter: greet
  → turns … tools … confirmations …
  → end_call tool or caller hangs up
  → shutdown callback: persist call record, transcript, outcome, metrics
```

Rules:

- The entrypoint in `src/agent/main.py` only wires things together. It does not contain business
  logic or prompt text.
- Load expensive per-process resources (VAD model, DB pool, HTTP clients) in the server's prewarm or
  setup function, not per call.
- Load per-call context (business config, caller lookup by phone number) **before** the greeting
  and in parallel. Budget: 300 ms or less. If it is slow, greet first and load in the background.
- Register a shutdown callback (`ctx.add_shutdown_callback`) for post-call work. It must finish even
  when the caller hangs up mid-tool.

## Per-Call State

One typed, mutable `Userdata` dataclass per call, attached with `AgentSession[Userdata]` and read
in tools with `context.userdata`:

```python
@dataclass
class Userdata:
    call_id: str
    business: BusinessConfig  # frozen, loaded at call start
    caller_phone: str | None  # from SIP; None for web calls
    caller: Caller | None = None  # set after lookup / verification
    is_verified: bool = False
    pending: PendingAction | None = None  # proposed booking awaiting "yes"
    outcome: CallOutcome = CallOutcome.IN_PROGRESS
```

- Keep in `Userdata` only what tools need across turns. The chat history is not your state store.
- Never trust the LLM to remember IDs. A tool that proposes an appointment stores it in
  `userdata.pending`. The confirm tool commits `userdata.pending` and does not take the details again
  as arguments.

## Latency Budget

Target **under 800 ms** from end of user speech to first agent audio, and never over 1.5 s of
silence.

| Stage | Budget | Lever |
|---|---|---|
| End-of-turn detection | 200–500 ms | Turn-detector model + VAD tuning |
| STT final | ≤ 200 ms | Streaming STT, keyword boosting for business terms |
| LLM time to first token | ≤ 400 ms | Model choice, short prompt, few tools, prompt caching |
| Tool call | ≤ 500 ms (read) / ≤ 1 s (write) | Indexes, pooled clients, caching |
| TTS time to first byte | ≤ 200 ms | Streaming TTS |

- If a tool can take more than about 1 s (calendar APIs, SMS), say a short holding phrase first
  ("One moment while I check that."). Vary the phrases.
- Do not chain more than two tool calls per turn. If a turn needs more, the tool design is wrong.
- Cache read-mostly data per call: services, hours, today's availability.

## Turn-Taking and Interruptions

- Use a semantic turn detector plus VAD. Tune the end-of-turn delay so callers reading out a phone
  number or email are not cut off mid-sequence. Prefer a slightly longer delay over interrupting.
- Interruptions are on by default. When the caller barges in, the agent stops talking and does not
  repeat what was already spoken.
- **Write tools must not be cut off half-done.** Inside write tools, disallow interruptions for the
  commit (`context.disallow_interruptions()` in livekit-agents 1.x), and make the operation
  idempotent so a retry after a cut is harmless.
- Use background noise cancellation for telephony.

## Spoken Output Rules

What the LLM generates is read aloud. Enforce these through the prompt and verify them in tests:

- No markdown, bullet points, emojis, tables or URLs. Say "our website" instead of reading a URL.
- One or two sentences per turn. Ask **one** question at a time.
- Dates and times are spoken naturally in the business's time zone: "Tuesday the 9th at 3:30 in
  the afternoon", never `2026-12-09T15:30:00Z`.
- Offer at most three time options at once.
- Read phone numbers in groups and confirmation codes character by character. Spell emails back
  using a phonetic alphabet when unsure.
- Prices: "forty-five dollars", not "$45.00".
- Tool results are shaped for speech (see [tools-and-services.md](tools-and-services.md#tool-results)),
  so the LLM does not have to reformat them.

## Handling STT Uncertainty

STT gets names, emails, numbers and rare words wrong. So:

- Confirm every captured identifier before using it in a write: "That's J-O-N, Jon?"
- Add business-specific vocabulary (service names, staff names, street names) as STT keywords or
  boost terms through `providers/`.
- Prefer caller ID over asking for a phone number. Prefer a confirmation code or phone match over
  free-text name matching.
- On two failed captures of the same field, offer an alternative: send a text with a link,
  transfer, or take a message.

## Confirmation Before Writes (Non-Negotiable)

Book, reschedule and cancel follow **propose → read back → explicit yes → commit**:

1. A tool such as `propose_booking(...)` validates, puts a short hold on the slot, stores
   `userdata.pending`, and returns a read-back sentence.
2. The agent reads it back and asks "Shall I book that?"
3. Only an explicit affirmative leads to `confirm_pending_action()`. "Hmm", "maybe" or silence do not count.
4. After the commit, say the result plus what happens next ("You'll get a text confirmation").

Cancel also requires the caller to be verified (see
[security-and-privacy.md](security-and-privacy.md#caller-verification)).

## Conversation Flow and Multi-Agent Handoff

- Start with **one** `ReceptionistAgent` and a small tool set. Split into specialist agents only
  when the prompt or tool list gets large enough to hurt accuracy or latency (roughly more than
  10 tools, or a prompt with distinct modes).
- When you split, use the framework's handoff (a tool returns the next Agent) and pass only the
  needed `Userdata`. Each agent has its own prompt file.
- Use structured sub-tasks (gathering name, phone or email with validation) as reusable task
  agents instead of copying the collection logic into several prompts.

## Fallbacks and Escalation

The agent must always have a way out:

- **Unknown answer** (RAG miss): say it doesn't know, then offer to take a message or transfer. Never guess.
- **Integration down** (calendar unreachable): apologise, offer to take a callback request,
  record it, and end gracefully. Don't loop.
- **Caller asks for a human** or is frustrated: transfer (SIP transfer) or take a message right
  away. Don't argue.
- **Silence:** after about 8 s, check in once ("Are you still there?"). After about 20 s, say goodbye and end the call.
- **Out of scope** (medical or legal advice, other businesses): decline briefly and redirect.

## Ending the Call

- An `end_call` tool lets the agent hang up after a goodbye. The prompt says when to use it. The
  goodbye must finish playing before the room closes.
- Set `userdata.outcome` (`BOOKED`, `RESCHEDULED`, `CANCELLED`, `FAQ_ANSWERED`, `TRANSFERRED`,
  `MESSAGE_TAKEN`, `ABANDONED`) before ending. The shutdown callback persists it.
- Post-call work (SMS confirmation, summary, analytics) runs after the call in the shutdown
  callback or a job queue, never while the caller waits.

## Telephony Notes

- Read caller number and dialed number from the SIP participant's attributes. Normalise to E.164.
- Support DTMF as a fallback input for confirmation codes when the line is noisy.
- Keep audio settings phone-appropriate (8 kHz narrowband): test with phone audio, not only a browser mic.
