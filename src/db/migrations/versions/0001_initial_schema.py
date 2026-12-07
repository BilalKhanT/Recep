"""initial core schema

Revision ID: 0001
Revises:
Create Date: 2026-12-06

Full core schema for the voice receptionist. The appointment double-booking
guard is a GiST exclusion constraint (scheduling.md); knowledge retrieval uses
pgvector + full-text (rag.md). Written as explicit SQL because several features
(tstzrange, EXCLUDE USING gist, generated tsvector, vector) are clearest and
most faithful expressed directly.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Fail fast instead of queueing behind live traffic (db-design.md).
    op.execute("SET lock_timeout = '5s'")

    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.execute(
        """
        CREATE TABLE businesses (
          id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          slug                text NOT NULL UNIQUE,
          name                text NOT NULL,
          business_type       text NOT NULL,
          timezone            text NOT NULL,               -- IANA, validated in app
          phone_e164          text,                        -- dialed number -> business
          agent_name          text NOT NULL DEFAULT 'Alex',
          greeting            text,
          prompt_faq          jsonb NOT NULL DEFAULT '[]'::jsonb,
          policies            jsonb NOT NULL DEFAULT '{}'::jsonb,
          recording_enabled   boolean NOT NULL DEFAULT false,
          transcript_enabled  boolean NOT NULL DEFAULT false,
          created_at          timestamptz NOT NULL DEFAULT now(),
          updated_at          timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE UNIQUE INDEX businesses_phone_e164_key ON businesses (phone_e164)")

    op.execute(
        """
        CREATE TABLE locations (
          id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          business_id  bigint NOT NULL REFERENCES businesses(id),
          name         text NOT NULL,
          timezone     text,                               -- overrides business tz if set
          address      text,
          created_at   timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX locations_business_id_idx ON locations (business_id)")

    op.execute(
        """
        CREATE TABLE staff (
          id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          business_id  bigint NOT NULL REFERENCES businesses(id),
          name         text NOT NULL,
          active       boolean NOT NULL DEFAULT true,
          created_at   timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX staff_business_id_idx ON staff (business_id)")

    op.execute(
        """
        CREATE TABLE services (
          id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          business_id      bigint NOT NULL REFERENCES businesses(id),
          name             text NOT NULL,
          duration_min     int NOT NULL CHECK (duration_min > 0),
          buffer_before_min int NOT NULL DEFAULT 0 CHECK (buffer_before_min >= 0),
          buffer_after_min  int NOT NULL DEFAULT 0 CHECK (buffer_after_min >= 0),
          price            numeric(10, 2),                 -- money is numeric, never float
          active           boolean NOT NULL DEFAULT true,
          created_at       timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX services_business_id_idx ON services (business_id)")

    op.execute(
        """
        CREATE TABLE staff_services (
          staff_id    bigint NOT NULL REFERENCES staff(id),
          service_id  bigint NOT NULL REFERENCES services(id),
          PRIMARY KEY (staff_id, service_id)
        )
        """
    )
    op.execute("CREATE INDEX staff_services_service_id_idx ON staff_services (service_id)")

    op.execute(
        """
        CREATE TABLE business_hours (
          id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          business_id  bigint NOT NULL REFERENCES businesses(id),
          staff_id     bigint REFERENCES staff(id),        -- null = applies to whole business
          weekday      int NOT NULL CHECK (weekday BETWEEN 0 AND 6),  -- 0 = Monday
          start_local  time NOT NULL,                      -- local wall-clock rule
          end_local    time NOT NULL,
          CHECK (end_local > start_local)
        )
        """
    )
    op.execute("CREATE INDEX business_hours_business_id_idx ON business_hours (business_id)")

    op.execute(
        """
        CREATE TABLE schedule_exceptions (
          id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          business_id  bigint NOT NULL REFERENCES businesses(id),
          staff_id     bigint REFERENCES staff(id),        -- null = whole business
          during       tstzrange NOT NULL,                 -- holiday / time off (blocked)
          reason       text,
          created_at   timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE INDEX schedule_exceptions_business_id_idx "
        "ON schedule_exceptions USING gist (business_id, during)"
    )

    op.execute(
        """
        CREATE TABLE callers (
          id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          business_id  bigint NOT NULL REFERENCES businesses(id),
          phone_e164   text NOT NULL,
          name         text,
          email        text,
          created_at   timestamptz NOT NULL DEFAULT now(),
          updated_at   timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    # One phone can belong to several people (family) — not unique on its own.
    op.execute("CREATE INDEX callers_business_phone_idx ON callers (business_id, phone_e164)")

    # ---- appointments: the database prevents double booking, not the LLM ----
    op.execute(
        """
        CREATE TABLE appointments (
          id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          public_code      text NOT NULL UNIQUE,            -- short, speakable code
          business_id      bigint NOT NULL REFERENCES businesses(id),
          staff_id         bigint NOT NULL REFERENCES staff(id),
          service_id       bigint NOT NULL REFERENCES services(id),
          caller_id        bigint NOT NULL REFERENCES callers(id),
          during           tstzrange NOT NULL,
          status           text NOT NULL CHECK (status IN
                             ('held','confirmed','cancelled','completed','no_show')),
          hold_expires_at  timestamptz,
          idempotency_key  text UNIQUE,
          source           text NOT NULL CHECK (source IN
                             ('voice','web','admin','calendar_sync')),
          created_at       timestamptz NOT NULL DEFAULT now(),
          updated_at       timestamptz NOT NULL DEFAULT now(),
          CHECK (status <> 'held' OR hold_expires_at IS NOT NULL),
          EXCLUDE USING gist (staff_id WITH =, during WITH &&)
            WHERE (status IN ('held','confirmed'))
        )
        """
    )
    op.execute(
        "CREATE INDEX appointments_caller_during_idx ON appointments (caller_id, lower(during))"
    )
    op.execute(
        "CREATE INDEX appointments_business_during_idx "
        "ON appointments (business_id, lower(during)) WHERE status = 'confirmed'"
    )

    op.execute(
        """
        CREATE TABLE calendar_connections (
          id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          business_id       bigint NOT NULL REFERENCES businesses(id),
          staff_id          bigint REFERENCES staff(id),
          provider          text NOT NULL CHECK (provider IN ('google','outlook','calcom','fake')),
          external_account  text,
          -- OAuth refresh token, application-level encrypted (security-and-privacy.md).
          encrypted_tokens  bytea,
          status            text NOT NULL DEFAULT 'active'
                             CHECK (status IN ('active','needs_reauth','disabled')),
          subscription_expires_at timestamptz,
          created_at        timestamptz NOT NULL DEFAULT now(),
          updated_at        timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE INDEX calendar_connections_business_id_idx ON calendar_connections (business_id)"
    )

    op.execute(
        """
        CREATE TABLE calendar_events_mirror (
          id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          connection_id  bigint NOT NULL REFERENCES calendar_connections(id) ON DELETE CASCADE,
          staff_id       bigint REFERENCES staff(id),
          external_id    text NOT NULL,
          during         tstzrange NOT NULL,               -- external busy block
          -- True when this row mirrors an event WE created (loop prevention).
          ours           boolean NOT NULL DEFAULT false,
          updated_at     timestamptz NOT NULL DEFAULT now(),
          UNIQUE (connection_id, external_id)
        )
        """
    )
    op.execute(
        "CREATE INDEX calendar_events_mirror_staff_during_idx "
        "ON calendar_events_mirror USING gist (staff_id, during)"
    )

    # Transactional outbox for retriable side effects (calendar writes, SMS).
    op.execute(
        """
        CREATE TABLE outbox (
          id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          business_id    bigint REFERENCES businesses(id),
          topic          text NOT NULL,                    -- e.g. 'appointment.confirmed'
          payload        jsonb NOT NULL,
          status         text NOT NULL DEFAULT 'pending'
                         CHECK (status IN ('pending','processing','done','failed')),
          attempts       int NOT NULL DEFAULT 0,
          available_at   timestamptz NOT NULL DEFAULT now(),
          last_error     text,
          created_at     timestamptz NOT NULL DEFAULT now(),
          updated_at     timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    # Supports `... FOR UPDATE SKIP LOCKED` polling of due, pending work.
    op.execute("CREATE INDEX outbox_due_idx ON outbox (available_at) WHERE status = 'pending'")

    # Per-call record, written in the shutdown callback (observability.md).
    op.execute(
        """
        CREATE TABLE calls (
          call_id              text PRIMARY KEY,
          business_id          bigint REFERENCES businesses(id),
          channel              text NOT NULL CHECK (channel IN ('sip','web')),
          caller_phone_masked  text,
          started_at           timestamptz NOT NULL,
          ended_at             timestamptz,
          duration_s           int,
          outcome              text NOT NULL,
          ended_by             text,
          appointment_id       bigint,
          prompt_version       text,
          llm_model            text,
          stt_model            text,
          tts_model            text,
          turn_count           int NOT NULL DEFAULT 0,
          tool_calls           jsonb NOT NULL DEFAULT '{}'::jsonb,
          latency_p50_ms       int,
          latency_p95_ms       int,
          interruptions        int NOT NULL DEFAULT 0,
          cost_usd_estimate    numeric(10, 4),
          error_code           text
        )
        """
    )
    op.execute("CREATE INDEX calls_business_started_idx ON calls (business_id, started_at)")

    # ---- knowledge base (rag.md) ----
    op.execute(
        """
        CREATE TABLE knowledge_documents (
          id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          business_id    bigint NOT NULL REFERENCES businesses(id),
          title          text NOT NULL DEFAULT '',
          source_type    text NOT NULL CHECK (source_type IN
                         ('pdf','docx','markdown','html','text','url')),
          source_ref     text,
          content_hash   text NOT NULL,                    -- sha256 of normalised text
          status         text NOT NULL DEFAULT 'queued'
                         CHECK (status IN ('queued','processing','ready','failed')),
          error          text,
          created_at     timestamptz NOT NULL DEFAULT now(),
          updated_at     timestamptz NOT NULL DEFAULT now(),
          UNIQUE (business_id, content_hash)
        )
        """
    )

    op.execute(
        """
        CREATE TABLE knowledge_chunks (
          id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
          business_id      bigint NOT NULL REFERENCES businesses(id),
          document_id      bigint NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
          ordinal          int NOT NULL,
          heading_path     text NOT NULL DEFAULT '',
          content          text NOT NULL,
          content_tsv      tsvector GENERATED ALWAYS AS (to_tsvector('english', content)) STORED,
          embedding        vector(1536) NOT NULL,
          embedding_model  text NOT NULL,
          token_count      int,
          content_hash     text,
          created_at       timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE INDEX knowledge_chunks_embedding_idx "
        "ON knowledge_chunks USING hnsw (embedding vector_cosine_ops)"
    )
    op.execute("CREATE INDEX knowledge_chunks_tsv_idx ON knowledge_chunks USING gin (content_tsv)")
    op.execute("CREATE INDEX knowledge_chunks_business_id_idx ON knowledge_chunks (business_id)")
    op.execute("CREATE INDEX knowledge_chunks_document_id_idx ON knowledge_chunks (document_id)")


def downgrade() -> None:
    for table in (
        "knowledge_chunks",
        "knowledge_documents",
        "calls",
        "outbox",
        "calendar_events_mirror",
        "calendar_connections",
        "appointments",
        "callers",
        "schedule_exceptions",
        "business_hours",
        "staff_services",
        "services",
        "staff",
        "locations",
        "businesses",
    ):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
