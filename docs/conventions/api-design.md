# API Design (HTTP Surface)

The FastAPI server is the system's non-voice surface: knowledge ingestion, webhooks, client tokens,
admin and dashboard reads. Callers never touch it. Operators, integrations and frontends do.

## When to Activate

- Adding or changing an endpoint in `src/api/`
- Adding a webhook receiver (calendar, LiveKit, SIP, SMS)
- Changing response or error shapes

## Endpoint Groups

```
# Health
GET  /healthz                                   # liveness
GET  /readyz                                    # DB + required integrations reachable

# Client access (web / mobile voice clients)
POST /api/v1/tokens                             # LiveKit room token + dispatch the agent

# Knowledge (see rag.md)
POST   /api/v1/knowledge/documents              # 202 Accepted, async job
GET    /api/v1/knowledge/documents[/{id}]
DELETE /api/v1/knowledge/documents/{id}
POST   /api/v1/knowledge/documents/{id}/reindex

# Business config (admin)
GET|PUT    /api/v1/business
GET|POST   /api/v1/services        PATCH|DELETE /api/v1/services/{id}
GET|POST   /api/v1/staff           PATCH|DELETE /api/v1/staff/{id}
GET|PUT    /api/v1/business-hours
GET|POST   /api/v1/schedule-exceptions

# Appointments (admin / dashboard; same services as the agent)
GET    /api/v1/appointments?from=&to=&status=&staff_id=
GET    /api/v1/appointments/{id}
POST   /api/v1/appointments/{id}/cancel

# Calls (read-only)
GET    /api/v1/calls?from=&to=&outcome=
GET    /api/v1/calls/{id}                       # summary, outcome, metrics, transcript (if allowed)

# Integrations
GET    /api/v1/calendar-connections
POST   /api/v1/calendar-connections/{provider}/oauth/start
GET    /api/v1/calendar-connections/{provider}/oauth/callback

# Webhooks (inbound; signature-verified, no user auth)
POST   /webhooks/livekit
POST   /webhooks/calendar/google
POST   /webhooks/calendar/outlook
POST   /webhooks/sms/{provider}
```

## Resource and Naming Rules

- Plural, lowercase, kebab-case nouns. Version prefix `/api/v1`. Webhooks are outside the version prefix.
- JSON fields are `snake_case`, the same as the Python models. Be consistent everywhere.
- Actions that don't map to CRUD use `POST /resource/{id}/action` (`/cancel`, `/reindex`). Use them sparingly.
- Timestamps in responses are ISO 8601 with offset (UTC `Z`). Include the business `timezone` where
  the client needs to render local times.

## Responses

```json
// success
{ "data": { ... } }
// collection
{ "data": [ ... ], "pagination": { "next_cursor": "...", "has_next": true } }
// error
{ "error": { "code": "validation_error", "message": "Request validation failed",
             "details": [ { "field": "email", "code": "invalid_format", "message": "..." } ] } }
```

- One exception handler maps `DomainError` subclasses to status codes:
  `NotFoundError → 404`, `SlotUnavailableError → 409`, `VerificationRequiredError → 403`,
  validation → `422`, `IntegrationError → 502`, anything unexpected → `500` with a generic message.
- Override FastAPI's default 422 body so it matches the error envelope.
- Use cursor pagination for calls, appointments and documents. These lists only grow.

## Status Codes

`200` read/update · `201` create (+ `Location`) · `202` accepted async job (+ `Location`) ·
`204` delete · `400` malformed · `401` unauthenticated · `403` forbidden · `404` · `409` conflict ·
`422` validation · `429` rate limited (+ `Retry-After`) · `502` upstream integration failed · `503` not ready.

## Validation

- Request and response bodies are Pydantic models (`extra="forbid"` on requests).
- Phone numbers are normalised to E.164 at the boundary. Time zones are validated against `zoneinfo`.
- Upload limits (size, MIME type) are checked before reading the whole body.

## Auth

- Admin and dashboard: bearer token (JWT or API key), checked by a FastAPI dependency. Every query
  is scoped to the token's `business_id`. A tenant can never read another tenant's data, even with a
  guessed ID.
- `POST /api/v1/tokens`: issues short-lived LiveKit tokens (≤ 15 min) for a specific room and
  identity. Rate-limited per IP. Never expose the LiveKit API secret.
- Webhooks: verify the provider's signature or validation token **before** parsing the body.
  Reject stale timestamps. Handle duplicate deliveries idempotently (store delivery IDs).

## Webhook Handling

- Acknowledge fast (`200`/`202` within about 1 s), and do the work in a job. Providers retry on
  slow or failed responses.
- Webhook handlers enqueue jobs. They never call calendars or LLMs inline.

## Checklist Before Shipping an Endpoint

- [ ] Plural kebab-case noun, correct method and status code
- [ ] Pydantic request/response models, error envelope on every failure path
- [ ] Auth dependency (or explicitly public), and tenant scoping in the query
- [ ] Rate limit on public or expensive endpoints
- [ ] Cursor pagination on lists
- [ ] Async jobs return `202` with a status resource
- [ ] No internal details (SQL, stack traces, vendor errors) in responses
- [ ] API test with `httpx.AsyncClient` covering success, validation, auth and not-found
- [ ] OpenAPI schema reviewed (FastAPI generates it, so make the models descriptive)
