# Scheduling and Calendar Integrations

Domain rules for availability, booking, rescheduling and cancelling, and for keeping external
calendars in sync. Generic Postgres rules are in [db-design.md](db-design.md).

## When to Activate

- Touching availability, slot computation, booking, reschedule or cancel logic
- Adding a calendar provider or changing sync
- Anything involving dates, times or time zones

## Time Rules (CRITICAL)

- Store every instant as `timestamptz` (UTC). Never store naive datetimes. Never store local time
  as a string.
- Each business (and optionally each location or staff member) has an IANA `timezone`
  (`Asia/Karachi`, `America/New_York`). Never a fixed UTC offset.
- Convert to local time **only** at the edges: when computing business-hour slots and when speaking
  or displaying. Use `zoneinfo`. Never add hours by hand.
- Business hours are stored as local wall-clock rules (weekday + local start/end) and expanded to
  UTC per date, so DST is handled correctly.
- Test DST transitions explicitly: the spring-forward gap and the fall-back repeated hour.
- "Today", "tomorrow" and "next Tuesday" are resolved in the **business** time zone, not the server's.

## Data Model (core)

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE TABLE appointments (
  id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  public_code      text NOT NULL UNIQUE,              -- short, speakable confirmation code
  business_id      bigint NOT NULL REFERENCES businesses(id),
  staff_id         bigint NOT NULL REFERENCES staff(id),
  service_id       bigint NOT NULL REFERENCES services(id),
  caller_id        bigint NOT NULL REFERENCES callers(id),
  during           tstzrange NOT NULL,
  status           text NOT NULL CHECK (status IN ('held','confirmed','cancelled','completed','no_show')),
  hold_expires_at  timestamptz,
  idempotency_key  text UNIQUE,
  source           text NOT NULL CHECK (source IN ('voice','web','admin','calendar_sync')),
  created_at       timestamptz NOT NULL DEFAULT now(),
  updated_at       timestamptz NOT NULL DEFAULT now(),
  CHECK (status <> 'held' OR hold_expires_at IS NOT NULL),
  -- the database, not the LLM, prevents double booking
  EXCLUDE USING gist (staff_id WITH =, during WITH &&)
    WHERE (status IN ('held','confirmed'))
);
CREATE INDEX ON appointments (caller_id, lower(during));
CREATE INDEX ON appointments (business_id, lower(during)) WHERE status = 'confirmed';
```

Other core tables: `businesses`, `locations`, `staff`, `services` (duration, buffer before/after,
price), `staff_services`, `business_hours` (weekly rules), `schedule_exceptions` (holidays, time
off), `callers` (E.164 phone, name, email), `calendar_connections`, `calendar_events_mirror`,
`outbox`.

- Use the `[)` (half-open) range bound everywhere, so back-to-back appointments don't overlap.
- Buffers are part of the blocked range. Store them in `during`, or in a separate `blocked` range
  used by the constraint.
- Use soft status changes, never `DELETE`. Cancelled rows keep history and free the slot through the
  constraint's `WHERE`.

## Availability

```
available = business hours (local rules → UTC for the date)
          − schedule exceptions
          − held/confirmed appointments
          − external calendar busy blocks (mirror table)
          → split into slots by service duration + buffers, on a fixed grid (e.g. 15 min)
          → filter: min notice, max advance window, staff who can perform the service
```

- Compute availability in a **pure function** that takes plain data and returns slots. Load the data
  in the service. This makes the hard logic unit-testable without a DB.
- Read external busy times from the local **mirror table**, not from the calendar API during the call.
- Offer slots spread across the day ("morning, early afternoon, late afternoon"), not the first
  three in a row.
- Availability is a hint. The booking commit is the real check, and can still fail with `SlotUnavailableError`.

## Booking Flow

1. `propose`: validate policy, then insert a `held` row with `hold_expires_at = now() + 5 min`. The
   exclusion constraint rejects conflicts at once. On conflict, return the nearest alternatives.
2. Caller confirms: `confirm` changes `held → confirmed` in one transaction, writes an outbox
   event (`appointment.confirmed`), and returns the public code.
3. After commit: an outbox worker pushes the event to the calendar and sends the SMS or email
   confirmation.
4. A periodic job deletes or expires holds past `hold_expires_at` (or the constraint's `WHERE`
   ignores expired holds through a status sweep).

Reschedule = propose a new hold, then on confirm, in **one transaction**: confirm the new row and
cancel the old one. The caller never ends up with zero or two appointments.

Cancel = verify caller, check the cancellation cutoff policy, `confirmed → cancelled`, outbox event.

## Caller Lookup

- Look up callers by E.164 phone from caller ID. A matching number identifies a **candidate**. It
  does not verify them (see [security-and-privacy.md](security-and-privacy.md#caller-verification)).
- One phone can belong to several people (family). If there are several matches, ask for a name.
- Create caller records at booking time, not at call start.

## Calendar Integrations

Source of truth: **our database owns appointments. External calendars own other busy time.**

- `CalendarProvider` protocol in `src/integrations/calendar/base.py`:

  ```python
  class CalendarProvider(Protocol):
      async def list_busy(self, conn: CalendarConnection, window: TimeRange) -> list[TimeRange]: ...
      async def upsert_event(
          self, conn: CalendarConnection, appt: Appointment
      ) -> ExternalEventRef: ...
      async def delete_event(self, conn: CalendarConnection, ref: ExternalEventRef) -> None: ...
      async def subscribe(self, conn: CalendarConnection, callback_url: str) -> Subscription: ...
  ```

  Adapters: `google/`, `outlook/` (Microsoft Graph), `calcom/`, plus `fake/` for tests.

- **Inbound (busy times):** subscribe to provider push notifications (webhooks). On notification,
  fetch the changes and update `calendar_events_mirror`. Also run a periodic full sync (for example
  every 15 min) to cover missed webhooks. Renew subscriptions before they expire.
- **Outbound (our bookings):** run only through the outbox worker, retried with backoff. Store the
  external event ID on the appointment. Upsert by our ID so retries don't duplicate events.
- **Loop prevention:** tag events we create (extended property or metadata with our appointment ID).
  Ignore them when they come back through inbound sync.
- **Conflicts:** if inbound sync finds an external event overlapping a confirmed appointment, do
  not auto-cancel. Flag it for staff review.
- Store OAuth tokens encrypted. Refresh them in the adapter. When a connection fails, mark it
  `needs_reauth` and alert. Calls keep working on the last mirrored data.
- The agent process never calls a calendar API synchronously during a turn, except as a last resort
  behind a holding phrase with a 2 s timeout.

## Policies (configurable per business, enforced in services)

`min_notice`, `max_advance_days`, `cancellation_cutoff`, `max_active_bookings_per_caller`,
`allow_same_day`, `require_email`, `slot_grid_minutes`, `hold_ttl`.
