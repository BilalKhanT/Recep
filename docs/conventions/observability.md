# Observability

You can't fix what you can't hear. Every call must be traceable from first ring to post-call jobs.

## When to Activate

- Adding logging, metrics or tracing
- Debugging latency, wrong answers or dropped calls
- Building call history or analytics features

## Correlation

- Every call has a `call_id` (use the room name or job ID). It is bound into the logging context at
  entrypoint start and added to every log line, tool log, outbox event and API record about that call.
- API requests have a `request_id` (middleware). Jobs carry the `call_id` or `request_id` that started them.

## Logging

- Structured JSON logs (`structlog` or stdlib `logging` with a JSON formatter). Human-readable in dev.
- Levels: `DEBUG` per-turn details (dev only), `INFO` call start/end and tool calls (name, duration,
  outcome), `WARNING` recoverable failures and fallbacks, `ERROR` unexpected exceptions.
- **Never log** transcripts, raw tool arguments containing PII, tokens or secrets. Log tool names,
  durations and outcome codes. See [security-and-privacy.md](security-and-privacy.md).

## Per-Call Record

Persisted in the shutdown callback to a `calls` table:

`call_id`, `business_id`, `channel` (sip/web), `caller_phone_masked`, `started_at`, `ended_at`,
`duration_s`, `outcome`, `ended_by` (agent/caller/timeout/error), `appointment_id` (if any),
`prompt_version`, `llm_model`, `stt_model`, `tts_model`, `turn_count`, `tool_calls` (names + counts),
`latency_p50_ms`, `latency_p95_ms`, `interruptions`, `cost_usd_estimate`, `error_code`.

Transcripts (if enabled) are stored separately with their own retention.

## Latency Metrics

Subscribe to the session's metrics events and record, per turn:

| Metric | Meaning | Alert if p95 > |
|---|---|---|
| `eou_delay_ms` | end of user speech → turn committed | 600 ms |
| `stt_ms` | STT final latency | 300 ms |
| `llm_ttft_ms` | LLM time to first token | 700 ms |
| `tool_ms` (per tool) | tool execution | 1,000 ms |
| `tts_ttfb_ms` | TTS time to first byte | 300 ms |
| `response_latency_ms` | end of user speech → first agent audio | 1,200 ms |

Export to Prometheus/OpenTelemetry. Keep a dashboard of p50/p95 per metric, per provider and per prompt version.

## Tracing

- Use OpenTelemetry spans for: call → turn → (stt, llm, tool, tts) and tool → service → (db, integration).
- LLM traces may go to a dedicated LLM-observability tool (Langfuse or similar), self-hostable for
  an open-source repo. Redact PII before export.

## Cost

- Record usage per provider per call (LLM tokens in/out, STT audio seconds, TTS characters) and
  estimate cost from a price table in config. Store it on the call record.

## Outcome Analytics

Track and chart: calls per day, outcome distribution, booking conversion (booking intent → booked),
transfer rate, "I don't know" rate (RAG misses), average handle time, abandoned calls. A rising
transfer or "don't know" rate is the main signal that the prompt or knowledge base needs work.

## Alerts

- Error rate per call > 2%, latency p95 over budget for 10 min, calendar connection
  `needs_reauth`, outbox backlog > N or oldest event > 10 min, provider fallback triggered.
