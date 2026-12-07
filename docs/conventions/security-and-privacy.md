# Security and Privacy

A voice agent is an unauthenticated public endpoint (a phone number) that can change records. Treat it that way.

## When to Activate

- Any tool that reads or changes an existing appointment or caller record
- Storing transcripts, recordings or caller data
- Handling secrets, OAuth tokens or webhooks
- Anything that puts external text into the LLM context

## Caller Verification

Caller ID can be spoofed. A phone match identifies a **candidate**. It does not prove identity.

| Action | Requirement |
|---|---|
| Book new appointment | None beyond collecting details |
| Answer FAQ | None |
| List own appointments | Phone match **+** one factor (name on booking, or confirmation code) |
| Reschedule / cancel | Phone match + one factor, **or** confirmation code + name |
| Change contact details | Confirmation code + name, or staff |

- Verification state lives in `Userdata.is_verified`, set only by the `verify_caller` tool's
  server-side check, never by the LLM's judgement.
- Tools that need verification check it in code and raise `VerificationRequiredError`.
- Limit attempts to 3 per call, then offer transfer or message. Log failed attempts.
- Never confirm whether a phone number or name exists in the system to an unverified caller
  ("I couldn't find a booking with those details" applies to both "not found" and "wrong details").
- Never read out another person's details, even someone sharing the same phone.

## Prompt Injection and Abuse

- The caller can say anything, and knowledge documents can contain anything. Neither can override
  the system prompt. **Rules that matter are enforced in tool code**: verification, confirmation,
  policy, tenant scoping.
- Tools only act on the current caller's and current business's data. Scoping comes from `Userdata`,
  never from LLM arguments.
- No tool runs arbitrary queries, URLs or code. Keep tools narrow.
- Rate-limit per caller number: calls per hour and bookings per day. Watch for bulk-booking abuse.
- Set a maximum call duration (for example 15 min) and maximum tool calls per call.

## PII and Data Retention

- PII collected: name, phone, email, appointment details, voice audio, and transcripts (which can
  contain anything, including health information for clinics).
- **Recording and transcript storage are off by default** and configurable per business. If on,
  play a recording disclosure in the greeting. Some jurisdictions require consent.
- Retention: configurable TTL per data type (default: transcripts 30 days, recordings 7 days, call
  metadata 1 year). A scheduled job purges expired data.
- Redact PII in logs: phone numbers masked (`+1555***0123`), no emails, no names, no transcripts in
  application logs. Transcripts go only to their own access-controlled storage.
- Support deletion requests: delete a caller and their transcripts and recordings by phone number,
  through an admin endpoint.
- For healthcare deployments (HIPAA or similar), all vendors that see audio or text (STT, LLM, TTS,
  hosting) need appropriate agreements. Document this in the README. Don't claim compliance.

## Secrets

- All secrets in env or a secret manager, typed `SecretStr`. `.env` is gitignored. `.env.example`
  has placeholders only.
- OAuth refresh tokens for calendars are encrypted at rest (application-level encryption with a key
  from env or KMS) and never returned by the API.
- LiveKit API secret stays server-side. Clients get short-lived scoped tokens only.
- Rotate on leak. Secrets never appear in logs, errors, prompts or tool results.

## Webhooks

- Verify signatures (LiveKit, Google channel token, Microsoft client state, SMS provider) before parsing.
- Reject replays: timestamp window + store delivery IDs.
- Webhook endpoints have no other auth, so they must do nothing but verify and enqueue.

## Dependencies

- Pin versions. Use `uv lock`. Enable Dependabot or Renovate.
- Review new dependencies for maintenance and licence (repo is open source: avoid GPL-incompatible
  choices if the licence is MIT/Apache).
