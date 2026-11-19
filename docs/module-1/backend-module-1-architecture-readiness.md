# SmartMail AI 2.0 — Backend Module 1
## Architecture and Database Readiness Assessment

**Status:** planning and inspection only. No source code, configuration, dependency, database, auth, or deployment change was made.
**Baseline:** `backend/` at version `0.3.0`, API prefix `/api/v1`, 169 passing tests, SQLite executed, PostgreSQL not executed.
**Evidence standard:** every claim below is grounded in source inspection or the existing audit. Unverified areas are labeled **unverified**.

---

## 1. Existing architecture assessment

### 1.1 Runtime and layering

The backend is a synchronous FastAPI monolith with a clean, conventional layering:

```text
HTTP request
  -> app/main.py                 app factory, CORS, exception envelope, lifespan
  -> app/api/router.py           aggregates feature routers under /api/v1
  -> app/api/routes/*.py         HTTP contracts, status codes, dependency wiring
  -> app/api/deps.py             DB session, bearer auth, session check, rate limit
  -> app/services/*.py           business logic, provider adapters, pure rules
  -> app/models/*.py             SQLAlchemy 2.0 typed ORM models
  -> app/db/session.py           engine, SessionLocal, SQLite foreign keys
  -> PostgreSQL / SQLite
```

Supporting layers:

- `app/schemas/*.py` — Pydantic v2 request/response contracts with camelCase aliases.
- `app/core/*.py` — configuration, security, time normalization, rate limiting, client IP, logging.
- `migrations/` — Alembic environment and two revisions.
- `tests/` — 169 executed tests, mostly API-level with a mocked Gmail transport.

### 1.2 Request lifecycle

1. `main.py:23` `lifespan` configures logging and, in development/test only, calls `init_db()` (`main.py:29-32`).
2. `main.py:42-46` installs CORS with configured origins.
3. `main.py:48` mounts all routes under `settings.api_v1_prefix`.
4. `main.py:57-82` normalizes validation and HTTP errors into `{error, detail}` envelopes; Pydantic `input`/`ctx` are stripped so passwords are not echoed.
5. `deps.py:38` `get_db` yields one `Session` per request and always closes it.
6. `deps.py:30` `get_current_user` decodes the bearer JWT, loads the user, requires `status == "active"`, and verifies the `jti` against `user_sessions` (`deps.py:44-48`).
7. Routes call services; services mutate ORM objects and commit explicitly at the route/service boundary.
8. `deps.py:63` `rate_limited` applies an in-process fixed-window limit keyed by IP (anonymous) or user id (authenticated).

This is a coherent design for a single-instance service. It is **not** yet a durable job architecture: sync and AI run inside the request.

### 1.3 Data model and ownership

Eleven tables exist (`models/__init__.py:10-29`):

- Identity: `users`, `user_sessions`.
- Mail: `email_accounts`, `email_messages`, `classifications`, `classification_overrides`.
- Engagement/governance: `feedback`, `user_preferences`, `consent_records`, `audit_events`, `sync_events`.

Ownership is enforced by joining through `email_accounts.user_id` in `email_service._load_emails` (`email_service.py:57-68`) and `_load_email` (`email_service.py:70-84`). This is the right pattern and should be preserved.

Key integrity constraints:

- `email_accounts` unique `(user_id, provider, provider_account_id)` (`mail.py:33`).
- `email_messages` unique `(account_id, provider_message_id)` (`mail.py:60`).
- `classifications.email_id` unique (`mail.py:96`).
- `classification_overrides.email_id` unique (`mail.py:119`).
- `user_preferences.user_id` unique (`engagement.py:37`).

These constraints make the Gmail import idempotent at the database level, not just in application code. That is a strength.

### 1.4 Security model

- Passwords: Argon2id (`security.py:23-33`).
- Access tokens: HS256 JWT with `sub`, `jti`, `iat`, `exp` (`security.py:36-55`).
- Sessions: server-side `user_sessions` rows; every request checks the `jti` (`deps.py:44-48`), so logout and password reset revoke immediately.
- Refresh tokens: Fernet-encrypted with a versioned key ring (`token_encryption.py:67-96`).
- OAuth state: signed JWT with audience `smartmail-gmail-oauth`, 10-minute TTL (`google_oauth.py:59-83`).
- Gmail scope: only `https://www.googleapis.com/auth/gmail.readonly` (`config.py:70`, `google_oauth.py:38-57`).
- Production safety: `config.py:172-197` refuses to boot outside development/test with demo mode, weak secrets, missing token key, missing Google credentials, disabled rate limiting, or the default SQLite URL.
- Rate limiting: per-process, documented (`ratelimit.py:1-26`).
- Error hygiene: validation errors omit raw input (`main.py:57-73`).

### 1.5 Strengths to build on

| Strength | Evidence | Why it matters for Module 1 |
| --- | --- | --- |
| Pure, deterministic rules engine | `classification.py` has no I/O; parity fixtures | Can be reused by sync, reclassify, AI fallback, and new intelligence features without a rewrite |
| Explainable output | `ClassificationResult` includes explanation, action, deadline, confidence | Future AI must remain advisory; rules remain the baseline |
| Idempotent import | unique constraints + `known`/`seen` sets (`import_service.py:34-58`) | Safe to retry jobs and re-run sync |
| Owner-scoped queries | `_load_emails` / `_load_email` join accounts | Prevents cross-tenant leaks as new tables are added |
| Session revocation | `session_service.py` + `deps.py` | Can add device management, MFA, and admin controls without replacing auth |
| Encrypted credentials | `token_encryption.py` key ring | Production-safe OAuth token rotation |
| Fail-closed config | `config.py:172-197` | New features can add required settings with the same pattern |
| Contract discipline | `schemas/*`, `serializers.py` | New modules can extend the API without breaking clients |
| Test depth | 169 tests, including parity and production config | A safety net for additive changes |

### 1.6 Weaknesses that block the next feature set

| Weakness | Evidence | Impact |
| --- | --- | --- |
| Sync is synchronous | `accounts.py:82-95` calls `account_service.sync_account` inline | Long requests, timeouts, no scheduling, no retry |
| Sync is capped without a cursor | `gmail_client.py:51-87`, `config.py:77-78` | Mail beyond 500 may never import; no incremental updates |
| Filtering/pagination in Python | `email_service.list_emails` (`email_service.py:124-151`) | Loads every email; latency/memory grow with mailbox |
| Analytics in Python | `analytics_service.summarize/compute` | Full scans per dashboard request |
| No durable jobs | No worker, queue, or scheduler | AI, deadline extraction, notifications, cleanup have nowhere to run |
| No outbound email | Password reset returns a dev token only (`auth.py:147-169`) | Reset and notifications cannot work in production |
| No deadline entity | `detected_deadline` is a `String(10)` on `classifications` (`mail.py:103`) | Cannot represent status, source, timezone, or reminders |
| No notification entity | Preferences JSON only (`engagement.py:44-46`) | No delivery, read state, or retries |
| No AI history | AI result is returned and discarded; only audit meta is stored (`ai/service.py:117-142`) | Cannot audit, compare, or evaluate AI over time |
| PostgreSQL unverified | Only SQLite executed; `psycopg` absent from `pyproject.toml` | Production DB behavior and migrations are unproven |
| No DB-level enums/checks | Categories/priorities are free strings in models | Invalid states possible outside the app |
| No observability | No metrics/tracing/structured logs | Cannot operate sync or jobs |
| No full account deletion | `DELETE /data` keeps user/sessions/audit (`data.py:46-57`) | Privacy lifecycle incomplete |

### 1.7 Architecture verdict

**Preserve the shape, harden the edges.** The monolith is appropriate for a student portfolio project. The next stage should not introduce microservices. It should add:

1. A PostgreSQL-verified persistence layer.
2. A durable, DB-backed job runner.
3. New domain tables for deadlines, notifications, AI analyses, and job state.
4. SQL-level querying for email and analytics.
5. Controlled, consent-gated content retrieval that never persists bodies.

---

## 2. Components to preserve

These components are working, tested, and aligned with the product constraints. **Do not rebuild them.**

| Component | File(s) | Reason to preserve |
| --- | --- | --- |
| Configuration and production guard | `core/config.py` | Fail-closed, explicit, already tested; extend with new flags |
| Password policy and hashing | `core/password_policy.py`, `core/security.py` | Correct Argon2id use; shared by register/reset |
| UTC normalization | `core/time.py` | Solves the SQLite-naive/PostgreSQL-aware mismatch cleanly |
| Session registry | `services/session_service.py`, `models.UserSession` | Immediate revocation; foundation for device/MFA features |
| OAuth state + token exchange | `services/google_oauth.py` | Narrow scope, signed state, no Google SDK dependency |
| Refresh-token encryption | `services/token_encryption.py` | Versioned key ring; rotation-safe |
| Gmail metadata client | `services/gmail_client.py` | Read-only, metadata-only, honest cap reporting |
| Import idempotency | `services/import_service.py`, unique constraints | Safe retries; the basis for a future job handler |
| Rules engine | `services/classification.py` | The product's explainable core; parity-tested |
| Serializers | `services/serializers.py` | Single camelCase contract; keep and extend |
| Pydantic base + pagination | `schemas/common.py` | Consistent aliasing and pagination shape |
| API error envelope | `main.py` | Stable client contract; no secret leakage |
| Owner-scoped query pattern | `email_service._load_emails/_load_email` | Reuse for every new table |
| Test suite | `tests/` | Regression safety for additive work |

**Explicit non-rebuild list:** authentication, session handling, Gmail OAuth, token encryption, the rules engine, the demo fixture pipeline, and the existing API paths. Extending them is cheaper and safer than replacing them.

---

## 3. Components to improve or extend

### 3.1 Improve (same component, changed internals)

| Component | Change | Why | Risk if unchanged |
| --- | --- | --- | --- |
| `account_service.sync_account` | Move the work into a job; return `202` + job id | Request-bound sync cannot scale or retry | Timeouts, duplicate syncs, no scheduling |
| `gmail_client.list_message_ids` | Add `historyId`/cursor incremental sync; keep cap as a safety bound | Cap alone can permanently miss older mail | Incomplete mailboxes |
| `import_service.new_gmail_messages` | Add normalization, batch inserts, per-message error isolation | Sequential per-message work is slow and fragile | Partial imports abort on one bad message |
| `email_service.list_emails` | Push filters/sort/limit into SQL; add cursor pagination | Python filtering loads the whole mailbox | Latency and memory growth |
| `analytics_service` | SQL aggregates or cached counters | Full scans per request | Dashboard cost grows with mailbox |
| `core/ratelimit.py` | Optional shared-store backend | Per-worker limits multiply | Inconsistent limits under multiple workers |
| `routes/preferences.py` | Validate enums; deep-merge notifications | Free-form values and whole-object replacement | Invalid state and lost settings |
| `models` | Add `CHECK`/enum constraints; add indexes | App-only validation is bypassable | Data quality drift |
| `config.py` | Add job, retention, content, notification settings | New features need explicit configuration | Hidden defaults and unsafe behavior |
| `README.md` | Correct the OAuth-stub claim | Documentation contradicts code | Operator confusion |

### 3.2 Extend (additive)

- New tables: `jobs`, `deadlines`, `reminders`, `notifications`, `notification_deliveries`, `ai_analyses`, `classification_runs`, `content_fetch_events`, `attachments` (metadata only), `user_consents` (or extend `consent_records`), `academic_profiles`, `job_applications`.
- New services: `job_service`, `content_service`, `deadline_service`, `notification_service`, `ai_analysis_service`, `academic_service`, `career_service`, `cleanup_service`.
- New routes: jobs, deadlines, notifications, intelligence, consents, health/readiness.
- New schemas: one per new resource, using `CamelModel`.
- New migrations: additive only, with indexes and constraints.

### 3.3 Replace (only with a technical reason)

| Candidate | Verdict | Reason |
| --- | --- | --- |
| In-process rate limiter | Replace only when multi-worker is required | Correct for single-instance; Redis adds operational cost |
| Mock AI provider | Replace only after a product-owner provider decision | Current mock is safe and testable; external AI is a privacy decision |
| SQLite default | Keep for dev/test; use PostgreSQL for staging/production | SQLite is excellent for zero-config local work |
| Sync-in-request | Replace with a job, keep a synchronous "wait" mode for dev | Preserves the current UX while adding durability |
| `String(36)` UUID PKs | Do **not** replace now | Works on both databases; native `UUID` is an optimization, not a blocker |

---

## 4. Database recommendations

### 4.1 Current SQLAlchemy and Alembic assessment

**What is good:**

- SQLAlchemy 2.0 typed `Mapped[...]` / `mapped_column(...)` throughout (`models/*.py`).
- Explicit relationships with `cascade="all, delete-orphan"` for owned data.
- `DateTime(timezone=True)` everywhere; `core/time.as_utc` normalizes SQLite's naive returns (`time.py:26-37`).
- Unique constraints encode identity for accounts and messages.
- Alembic reads `DATABASE_URL` from settings (`migrations/env.py:18`), uses `compare_type=True` (`env.py:35,51`), and uses batch mode only for SQLite (`env.py:52`).
- Two linear revisions: initial schema (`3820e7a8db00`) and sessions/password-reset (`b2f1a3c4d5e6`).

**What must change for PostgreSQL:**

1. **Add the driver.** `pyproject.toml` does not include `psycopg` (or `psycopg2`), while `.env.example` documents `postgresql+psycopg://`. Add `psycopg[binary]` (psycopg 3) and test it.
2. **Execute migrations on PostgreSQL.** Tests use `Base.metadata.create_all` (`tests/conftest.py`), not Alembic. Add a CI job that runs `alembic upgrade head` and the full suite against PostgreSQL.
3. **Use JSONB where querying matters.** Generic `sa.JSON` works on PostgreSQL, but `JSONB` supports indexing and containment. Use `sa.JSON().with_variant(postgresql.JSONB, "postgresql")` so SQLite tests still pass.
4. **Add indexes for real access paths.** At minimum:
   - `email_messages (account_id, received_at DESC)`
   - `email_messages (account_id, is_unread)`
   - `classifications (category, priority)`
   - `classifications (needs_review)`
   - `classification_overrides (verdict)`
   - `feedback (user_id, created_at)`
   - `audit_events (user_id, created_at)`
   - `sync_events (account_id, created_at DESC)`
5. **Add DB-level constraints.** `CHECK` constraints or PostgreSQL enums for `users.status`, `users.auth_provider`, `email_accounts.status`, `classifications.category`, `classifications.priority`, `feedback.verdict`, `classification_overrides.verdict`, `consent_records.consent_type`, `sync_events.status`.
6. **Decide on native `UUID`.** Optional. `String(36)` is portable; native `UUID` saves space and improves index locality. Do not change as part of Module 1 unless a migration test proves the conversion.
7. **Add naming conventions.** A `MetaData(naming_convention=...)` makes constraint names deterministic and downgrades safer.
8. **Set connection policy.** `pool_pre_ping=True` already exists (`db/session.py:20`). Add `pool_size`, `max_overflow`, `pool_recycle`, and statement timeouts for PostgreSQL.
9. **Add migration tests.** Upgrade from empty, downgrade to base, upgrade again; assert the schema matches models with `compare_metadata`.
10. **Do not rely on `create_all` outside dev/test.** `main.py:29-32` already gates this correctly.

### 4.2 Is Supabase PostgreSQL suitable?

**Yes — as a managed PostgreSQL database — with conditions.**

Supabase provides standard PostgreSQL, backups, connection pooling (Supavisor), observability, and optional extensions. FastAPI can remain the only business-logic and authentication layer. The current architecture does not depend on SQLite-specific behavior except batch migrations and the `PRAGMA foreign_keys` hook (`db/session.py:29-35`), both of which are correctly gated.

**Recommended Supabase posture:**

| Concern | Recommendation |
| --- | --- |
| Database | Use Supabase Postgres as the managed DB |
| Auth | **Keep the existing FastAPI JWT + `user_sessions` auth.** Do not migrate to Supabase Auth |
| Browser access | **Do not expose Supabase directly to the browser.** Keep the service-role key server-side only |
| RLS | Not required if the backend is the only DB client. If the browser ever gets a Supabase client, RLS becomes mandatory and the auth model must be redesigned |
| Connection | Use the Supabase pooler for the app; use the direct/session connection for Alembic migrations |
| Driver | `postgresql+psycopg://` with psycopg 3; disable server-side prepared statements if using transaction pooling |
| Migrations | Alembic only; never edit schema in the Supabase dashboard |
| Extensions | `pg_trgm` for search, `pgcrypto` for UUIDs if needed; `pg_cron` only for maintenance, not business logic |
| Backups | Enable PITR/backups; document restore drills |
| Limits | Know connection limits, statement timeouts, and egress; set `pool_size` accordingly |
| Region | Choose the region closest to users and compliant with the project’s data policy |

**Why not Supabase Auth now:** the current auth is already tested, has server-side revocation, Argon2id, password reset, and a session registry. Replacing it would be a high-risk rewrite with no feature gain. Supabase Auth can be reconsidered only if the product needs social login, hosted MFA, or managed email verification.

**Why not direct browser-to-Supabase:** it would bypass FastAPI’s ownership checks, rate limits, audit events, and consent gating, and would force RLS policies that duplicate the service layer. Keep one enforcement point.

### 4.3 Table-by-table recommendations

Legend: **Keep** = no schema change required now; **Extend** = additive columns/indexes; **New** = new table.

#### Users and sessions

| Table | Verdict | Recommended additions |
| --- | --- | --- |
| `users` | Extend | `email_verified_at`, `last_login_at`, `deleted_at`, `timezone`, `locale`; keep `password_hash` nullable for OAuth; either populate `google_sub` or remove it from the active path |
| `user_sessions` | Extend | `last_seen_at`, `user_agent`, `ip_hash`, `revoked_reason`; index `(user_id, expires_at)`; add a retention cleanup job |

Notes: `users.email` is unique and indexed (`user.py:31`). Keep the case-normalization rule (lowercase at registration) and consider a `citext` or functional unique index on PostgreSQL if email case sensitivity becomes a concern.

#### Gmail accounts and email metadata

| Table | Verdict | Recommended additions |
| --- | --- | --- |
| `email_accounts` | Extend | `sync_cursor` (history id or page token), `sync_state`, `last_error`, `last_sync_started_at`, `last_sync_finished_at`, `watch_expiration`, `provider_metadata` JSONB; keep the unique identity constraint |
| `email_messages` | Extend | `rfc_message_id`, `content_hash`, `normalized_subject`, `label_ids` JSONB, `size_estimate`, `body_state` (`none` only for now), `has_calendar_invite`; indexes on `(account_id, received_at DESC)` and `(account_id, is_unread)` |
| `classifications` | Extend | `signals` JSONB, `model_version`, `input_hash`, `deadline_id` FK later; consider append-only `classification_runs` instead of mutating in place |
| `classification_overrides` | Extend | `reason`, `source` (`user` / `admin`), `created_at`; keep one override per email |

Notes: `email_messages` intentionally has no body column (`mail.py:57-89`). Preserve that. Add `content_hash` and `rfc_message_id` for deduplication across accounts and re-syncs. Do not add a `body` column.

#### Feedback and consent

| Table | Verdict | Recommended additions |
| --- | --- | --- |
| `feedback` | Extend | `classifier_version`, `model_version`, `snapshot` JSONB, `notes`; keep append-only history |
| `consent_records` | Extend | `scope` (`ai_processing`, `content_processing`, `notifications`), `revoked_at`, `ip_hash`, `evidence` JSONB; keep append-only grant/revoke history |

Notes: the current AI consent is a boolean on `user_preferences` plus a `ConsentRecord` row (`preferences.py:38-68`). For body retrieval and external AI, consent must be **purpose-specific, versioned, and revocable**. Keep the append-only record and derive the current state from the latest event, rather than relying only on the boolean.

#### Audit and sync events

| Table | Verdict | Recommended additions |
| --- | --- | --- |
| `audit_events` | Extend | index `(user_id, created_at)`, `request_id`, `ip_hash`, `actor_type`; define retention (e.g. 90 days for product events, longer for security events) |
| `sync_events` | Extend | `started_at`, `finished_at`, `cursor_before`, `cursor_after`, `error_code`, `attempt`, `job_id`; keep `added` and status |

Notes: `audit_events.meta` is JSON; use JSONB on PostgreSQL. `sync_events` currently stores a human message (`engagement.py:94-104`); add machine-readable fields so the UI and jobs can reason about failures.

#### Future AI analysis records

**New table: `ai_analyses`**

| Column | Type | Purpose |
| --- | --- | --- |
| `id` | UUID/string PK | Analysis id |
| `user_id` | FK users | Owner |
| `email_id` | FK email_messages | Subject message |
| `provider` | text | Provider name |
| `model` | text | Model identifier |
| `prompt_version` | text | Reproducibility |
| `input_hash` | text | Hash of the exact minimized input; never the raw body |
| `input_metadata` | JSONB | Subject/snippet/from/attachment flags used |
| `rules_snapshot` | JSONB | Rules result at analysis time |
| `ai_output` | JSONB | Strict-validated provider output |
| `consensus` | boolean | Agreement with rules |
| `applied` | boolean | Always false until a deliberate product decision |
| `needs_review` | boolean | Final advisory flag |
| `latency_ms` | integer | Operational metric |
| `token_usage` | JSONB | Cost/usage metadata |
| `consent_version` | text | Consent under which it ran |
| `created_at` | timestamptz | Audit |

Indexes: `(user_id, created_at DESC)`, `(email_id, created_at DESC)`, `(provider, model)`.

Retention: define a window (e.g. 90 days) and delete raw `ai_output` while keeping aggregate metrics if required.

#### Future deadlines and reminders

**New table: `deadlines`**

| Column | Type | Purpose |
| --- | --- | --- |
| `id` | PK | Deadline id |
| `user_id` | FK users | Owner |
| `email_id` | FK email_messages | Source |
| `due_at` | timestamptz nullable | Exact deadline if known |
| `due_date` | date nullable | Date-only deadline |
| `timezone` | text | Interpretation of `due_at`/`due_date` |
| `source` | text | `rules`, `ai`, `user` |
| `confidence` | float | Extraction confidence |
| `status` | text | `open`, `done`, `dismissed`, `expired` |
| `extracted_text` | text | Short evidence phrase, not the body |
| `created_at` / `updated_at` | timestamptz | Audit |

Indexes: `(user_id, status, due_at)`, `(email_id)`.

**New table: `reminders`**

| Column | Type | Purpose |
| --- | --- | --- |
| `id` | PK | Reminder id |
| `deadline_id` | FK deadlines | Target |
| `user_id` | FK users | Owner |
| `channel` | text | `in_app`, `email`, `push` |
| `offset_minutes` | integer | Relative to deadline |
| `scheduled_at` | timestamptz | When to send |
| `sent_at` | timestamptz nullable | Delivery time |
| `status` | text | `pending`, `sent`, `failed`, `cancelled` |
| `attempt` | integer | Retry count |
| `dedupe_key` | text unique | Idempotency |

#### Future notifications

**New tables: `notifications` and `notification_deliveries`**

`notifications`: `id`, `user_id`, `type`, `title`, `body`, `data` JSONB, `read_at`, `created_at`, `expires_at`.
`notification_deliveries`: `id`, `notification_id`, `channel`, `status`, `attempt`, `last_error`, `sent_at`, `dedupe_key`.

Use an outbox pattern: write the notification and delivery intent in the same transaction as the triggering event, then let the worker deliver. This prevents lost notifications and duplicate sends.

#### Future jobs

**New table: `jobs`**

| Column | Type | Purpose |
| --- | --- | --- |
| `id` | PK | Job id |
| `type` | text | `gmail.sync`, `ai.analyze`, `deadline.extract`, `notification.send`, `cleanup.run` |
| `user_id` | FK nullable | Owner, when applicable |
| `payload` | JSONB | Job input |
| `status` | text | `queued`, `running`, `succeeded`, `failed`, `cancelled` |
| `attempt` | integer | Retry count |
| `max_attempts` | integer | Policy |
| `run_at` | timestamptz | Scheduling |
| `locked_at` / `locked_by` | timestamptz / text | Worker lease |
| `last_error` | text | Diagnostics |
| `idempotency_key` | text unique | Deduplication |
| `created_at` / `updated_at` | timestamptz | Audit |

Indexes: `(status, run_at)`, `(user_id, created_at DESC)`, `(type, status)`.

### 4.4 Proposed future ERD

```mermaid
erDiagram
    users ||--o{ user_sessions : owns
    users ||--o{ email_accounts : connects
    users ||--o{ user_preferences : has
    users ||--o{ consent_records : grants
    users ||--o{ audit_events : generates
    users ||--o{ feedback : submits
    users ||--o{ jobs : owns
    users ||--o{ deadlines : owns
    users ||--o{ notifications : receives
    users ||--o{ ai_analyses : requests
    email_accounts ||--o{ email_messages : contains
    email_accounts ||--o{ sync_events : logs
    email_messages ||--|| classifications : has
    email_messages ||--o| classification_overrides : corrected_by
    email_messages ||--o{ feedback : receives
    email_messages ||--o{ ai_analyses : analyzed_by
    email_messages ||--o{ deadlines : yields
    deadlines ||--o{ reminders : schedules
    notifications ||--o{ notification_deliveries : delivers
    jobs ||--o{ sync_events : produces
```

### 4.5 Migration strategy

1. **Additive only.** New tables and nullable columns first; backfill; then add constraints.
2. **One logical change per revision.** Keep revision messages descriptive.
3. **Portable types.** Use `sa.JSON().with_variant(JSONB, "postgresql")`; use `DateTime(timezone=True)`; avoid database-specific defaults in models.
4. **Constraint naming.** Add a `naming_convention` to `Base.metadata` before creating new constraints.
5. **Test both databases.** SQLite for fast tests; PostgreSQL for the migration/CI lane.
6. **Never edit Supabase schema by hand.** Alembic is the source of truth.
7. **Downgrade discipline.** Every migration should have a working downgrade, even if production rollbacks are rare.
8. **Data migration scripts.** For backfills, use idempotent scripts or `op.execute` with guards.
9. **Zero-downtime pattern.** Add column -> dual-write -> backfill -> switch reads -> drop old column in a later release.
10. **Seed/demo data.** Keep demo seeding in development only; do not ship fixture data to production.

---

## 5. Email-processing recommendations

### 5.1 Current behavior

- Sync requests `format=metadata` only (`gmail_client.py:89-126`).
- Stored fields: from, to, subject, snippet, received time, unread, attachment flag (`mail.py:57-89`).
- Classification uses subject + snippet; `body=""` for real Gmail (`import_service.py:74-101`).
- `GET /emails/{id}` always returns `body: ""` (`serializers.py:64-67`).
- Demo bodies are never persisted; `fixture_body` re-expands them for reclassify and AI (`demo_data.py:150-163`).

### 5.2 Target pipeline

```text
Gmail metadata sync
  -> normalize headers/addresses/subject/snippet
  -> deduplicate (provider id, rfc Message-ID, content hash)
  -> persist metadata
  -> rules classify (always)
  -> optional: controlled body fetch (explicit consent)
  -> optional: normalize body text in memory
  -> optional: AI analysis (explicit consent, advisory)
  -> derive deadlines
  -> notify
```

### 5.3 Controlled message-body retrieval

**Design rules:**

1. **Default remains metadata-only.** No body is fetched during routine sync.
2. **Purpose-bound consent.** Introduce `content_processing` consent, separate from `ai_processing`. Record scope, version, timestamp, and revocation.
3. **Per-request explicit action.** A user action such as "Analyze this email" or "Extract deadline" triggers the fetch. Do not fetch bodies speculatively.
4. **Read-only scope.** Use the existing `gmail.readonly` token. Fetch `format=full` only for the requested message.
5. **In-memory processing.** Parse MIME, prefer `text/plain`, convert HTML to text, strip quoted replies and signatures, cap length (e.g. 20k characters), and discard the raw body after the operation.
6. **No persistence by default.** Store only derived artifacts (classification, deadline, summary) and a `content_fetch_events` audit row with `email_id`, `purpose`, `fetched_at`, `content_hash`, `char_count`, and `provider`. Never store the body, HTML, or attachments.
7. **Optional short-lived cache.** If repeated processing is needed, use an encrypted cache with a TTL of 5–15 minutes and a hard delete. Do not use the database or object storage for bodies in Module 1.
8. **Logging.** Never log bodies, snippets at debug level, tokens, or full headers. Log ids and counts only.
9. **User visibility.** Show when content is being processed and allow immediate cancellation.
10. **Kill switch.** A configuration flag disables all body retrieval without a deploy.

**Suggested interface (not implemented):**

```python
class EmailContentService:
    def fetch_for_processing(self, user, email_id, purpose: str) -> NormalizedContent: ...
    def normalize(self, raw_mime: bytes) -> NormalizedContent: ...
```

`NormalizedContent` contains `text`, `content_hash`, `char_count`, `truncated`, `has_attachments`, and `attachment_metadata` — no raw MIME.

### 5.4 Attachment metadata

- Keep `has_attachments` as a boolean.
- Add `attachment_metadata` JSONB: `filename`, `mime_type`, `size`, `sha256` (if available from metadata), `is_inline`.
- Do **not** download attachment content in Module 1.
- If a future feature needs attachment text, treat it as a separate consent scope and a separate retention decision.

### 5.5 Message normalization

A `NormalizedMessage` should provide:

- Canonical from/to addresses and display names.
- Normalized subject (trim prefixes such as `Re:`, `Fwd:`; preserve original).
- Plain text body, with HTML converted and whitespace collapsed.
- Quoted-reply and signature stripping (best effort, flagged).
- Language hint (optional; do not add a dependency yet).
- `content_hash` over normalized text for deduplication.
- `received_at` normalized to UTC.
- Thread id and RFC `Message-ID` when available.

### 5.6 Deduplication

Three layers:

1. **Provider identity:** existing unique `(account_id, provider_message_id)`.
2. **Cross-account identity:** `rfc_message_id` when present; otherwise a hash of `(from, to, subject, received_at)`.
3. **Content identity:** `content_hash` of normalized text, used only when a body is fetched.

Do not merge messages across accounts automatically; flag duplicates for the user instead.

### 5.7 Classification and AI in the pipeline

- Rules always run on metadata at sync time. This keeps the product useful without consent for bodies.
- When content is available, re-run rules with the normalized text and store a new `classification_runs` row (recommended) or update the current row with a version bump.
- AI runs only after explicit consent and only on minimized/redacted text. The rules result remains authoritative; `applied` stays `false`.
- Store the AI input hash and output, never the raw input body.

### 5.8 Privacy guardrails

- Data minimization: send only what the task needs.
- Purpose limitation: separate consent for content processing, AI, and notifications.
- Storage limitation: no bodies; TTL for any cache; retention for derived data.
- Transparency: show what was processed and why.
- Deletion: deleting an email/account deletes derived rows via cascades; content cache entries expire.
- Audit: log the fact of processing, not the content.

---

## 6. Background-processing recommendations

### 6.1 Current state

There is no worker, queue, scheduler, or durable job record. Sync runs inline (`accounts.py:82-95`), and AI analysis runs inline (`ai.py:30-50`). `sync_interval_minutes` is stored but unused (`engagement.py:46`). This is the largest architectural gap for the next feature set.

### 6.2 Options

| Option | Pros | Cons | Fit for this project |
| --- | --- | --- | --- |
| FastAPI `BackgroundTasks` | Zero infrastructure | Not durable; dies with the process; no retries | Only for fire-and-forget, not sync/AI |
| DB-backed jobs + one worker | No new infrastructure; durable; easy to reason about; uses PostgreSQL `SKIP LOCKED` | Manual worker loop; limited throughput | **Recommended for the portfolio** |
| Redis + `arq`/`rq` | Simple, fast, good ecosystem | Another service to run and secure | Good later step |
| Celery + Redis/RabbitMQ | Mature, scheduling, retries | Heaviest operationally | Overkill now |
| Cloud queue (SQS/Cloud Tasks) | Managed, scalable | Vendor lock-in, cost, setup | Later, if deployed |

### 6.3 Recommended architecture (portfolio-appropriate)

**A DB-backed job queue with a single worker process.**

Components:

1. `jobs` table (Section 4.3).
2. A `worker` process (separate command, e.g. `python -m app.worker`) that:
   - Claims one job at a time with `SELECT ... FOR UPDATE SKIP LOCKED` on PostgreSQL.
   - On SQLite (dev), uses a single worker and a transaction-level lock.
   - Executes a registered handler by `job.type`.
   - Marks success/failure, increments attempts, and schedules retries with exponential backoff + jitter.
   - Emits structured logs with `job_id`, `type`, `attempt`, `duration_ms`.
3. A scheduler (APScheduler in the worker, or a `jobs` row created by a cron-like loop) for:
   - Periodic Gmail sync per account, honoring `sync_interval_minutes`.
   - Deadline reminder evaluation every minute.
   - Notification delivery.
   - Nightly cleanup.
4. Handlers are **idempotent** and keyed by `idempotency_key`:
   - `gmail.sync`: one job per account; advisory lock on `account_id`.
   - `gmail.incremental`: uses `historyId`/cursor.
   - `ai.analyze`: one job per email/consent version.
   - `deadline.extract`: one job per email/classification version.
   - `notification.send`: one job per notification/channel.
   - `cleanup.run`: sessions, audit retention, job history, expired cache.

**Why this fits:** it adds one table and one process, not a distributed system. It can be tested with the existing SQLite suite. It scales later by replacing the claim loop with Redis/Celery while keeping the same handlers.

### 6.4 Gmail synchronization jobs

- Keep a synchronous "wait for result" mode for local dev and tests.
- In production, `POST /accounts/{id}/sync` returns `202 Accepted` with a job id.
- Job steps:
  1. Load account; verify `connected`.
  2. Decrypt refresh token; refresh access token.
  3. If a cursor exists, call `users.history.list` (or `messages.list` with `q=after:...`); otherwise full metadata sync with the cap.
  4. Fetch metadata sequentially or with bounded concurrency (start sequential; add a semaphore later).
  5. Insert/classify idempotently in batches.
  6. Persist the new cursor and `sync_events`.
  7. Emit metrics: fetched, added, skipped, failed, duration.
- Retry policy: 429 and 5xx with exponential backoff; 401 -> mark account `needs_reconnect`; 403 -> surface scope/permission error.
- Concurrency: one active sync per account via a DB advisory lock or `sync_state`.

### 6.5 Incremental updates

- Store `history_id` on `email_accounts`.
- After a successful sync, store the latest `historyId` from the Gmail profile or list response.
- On the next sync, call `users.history.list` with `startHistoryId`; handle `historyId` too old by falling back to a full sync.
- Optional: `users.watch` with Pub/Sub for near-real-time updates. This adds Google Cloud infrastructure and is **not** recommended for Module 1.

### 6.6 Retry handling

- Retries are per job, not per request.
- Backoff: `min(max_delay, base * 2^attempt) + jitter`.
- Max attempts per job type (e.g. sync 5, AI 3, notification 5).
- Dead-letter state after max attempts; surface in the UI and audit.
- Never retry non-idempotent side effects without a dedupe key.
- Honor `Retry-After` for Gmail 429.

### 6.7 AI analysis jobs

- Consent check at enqueue and at execution (consent may be revoked in between).
- Minimize input: metadata only by default; body only if `content_processing` consent exists.
- Provider timeout and circuit breaker.
- Store `ai_analyses` with input hash, output, latency, usage, consent version.
- `applied=false` always until a deliberate product decision.
- Cost caps per user/day.

### 6.8 Deadline extraction jobs

- Trigger after a new classification or a reclassify.
- Rules-first: use `detect_deadline` on subject/body when available.
- Optional AI extraction only with consent.
- Persist `deadlines` with source, confidence, and status.
- Recompute reminders when a deadline changes.

### 6.9 Notification delivery jobs

- Outbox pattern: write `notifications` + `notification_deliveries` in the triggering transaction.
- Worker sends via channel adapters:
  - In-app: no external dependency; mark delivered when fetched.
  - Email: requires a transactional provider (not present).
  - Push: requires device tokens (not present).
- Respect preferences, quiet hours, timezone, and digest batching.
- Deduplicate with `dedupe_key`; retry transient failures; never duplicate a sent notification.

### 6.10 Cleanup tasks

- Expired sessions: delete rows where `expires_at < now - grace`.
- Audit retention: delete product audit events older than the policy; keep security events longer.
- Job history: delete succeeded jobs older than N days; keep failed jobs longer.
- Notification history: delete old read notifications.
- Content cache: hard-expire entries.
- Orphaned rows: rely on cascades; add a periodic integrity check.

### 6.11 Operational shape

- One web process, one worker process, one PostgreSQL database.
- Health endpoints: `/health/live` (process) and `/health/ready` (DB + queue).
- Structured logs with `request_id`, `user_id`, `job_id`.
- Metrics: queue depth, job duration, failure rate, sync coverage, notification delivery rate.
- Runbook: start worker, inspect jobs, retry dead letters, rotate keys.

---

## 7. API changes required

### 7.1 Existing APIs that already support the next features

| Area | Endpoints | Reuse |
| --- | --- | --- |
| Auth | `/auth/register`, `/login`, `/demo`, `/logout`, `/me`, `/sessions` | Keep; add verification/MFA later |
| Accounts | `GET /accounts`, `GET /accounts/sync-events`, `POST /accounts/gmail/{connect,auth-url,callback}`, `DELETE /accounts/{id}`, `POST /accounts/{id}/sync` | Keep; wrap sync in a job |
| Email | `GET /emails`, `GET /emails/{id}`, `GET/PATCH /emails/{id}/classification`, `POST /emails/{id}/reclassify`, `POST /emails/{id}/feedback` | Keep; add new fields/filters |
| Analytics | `GET /analytics/summary`, `GET /analytics` | Keep; add ranges |
| Preferences | `GET/PATCH /preferences` | Keep; validate and extend |
| Data rights | `GET /data/export`, `DELETE /data` | Keep; add full deletion |
| AI | `GET /ai/status`, `POST /emails/{id}/ai/analyze` | Keep; add history/batch |

### 7.2 Endpoints that need extension (non-breaking)

| Endpoint | Extension |
| --- | --- |
| `POST /accounts/{id}/sync` | Accept `mode` (`full`/`incremental`) and return `202` + `jobId` when async; keep synchronous behavior behind a flag for dev |
| `GET /emails` | Add `hasDeadline`, `deadlineStatus`, `aiState`, `label`, `cursor`; keep page/pageSize |
| `GET /emails/{id}` | Add `contentState`, `attachments` metadata, `deadlines`, `aiAnalyses` summary |
| `GET /analytics` | Add `from`, `to`, `timezone`, `groupBy` |
| `PATCH /preferences` | Validate `defaultView`/`theme`; deep-merge `notifications`; add `timezone`, `quietHours`, `channels`, `contentConsent` |
| `GET /data/export` | Add new tables; offer async export for large accounts |
| `DELETE /data` | Add `?scope=mailbox|account` (full deletion requires explicit confirmation) |
| `GET /ai/status` | Add provider/model availability, consent scopes, and quota |
| `POST /emails/{id}/ai/analyze` | Add `Idempotency-Key`; optionally enqueue and return `202` |

### 7.3 Genuinely new endpoints (future modules; do not create yet)

**Jobs**
- `GET /jobs` — list current user’s jobs.
- `GET /jobs/{id}` — status, attempts, error.
- `POST /jobs/{id}/cancel`.
- `POST /jobs/{id}/retry`.

**Content processing**
- `POST /emails/{id}/content/fetch` — consent-gated, returns transient normalized text with `Cache-Control: no-store`.
- `GET /emails/{id}/content/status` — whether processing is allowed and what was derived.
- `GET /consents` / `POST /consents` / `DELETE /consents/{id}` — purpose-specific consent management.

**Deadlines and reminders**
- `GET /deadlines` — filters: status, from, to, category.
- `GET /deadlines/{id}`.
- `PATCH /deadlines/{id}` — status, due date, dismiss.
- `POST /emails/{id}/deadlines/extract` — enqueue extraction.
- `GET /reminders` / `PATCH /reminders/{id}`.

**Notifications**
- `GET /notifications`.
- `PATCH /notifications/{id}/read`.
- `POST /notifications/read-all`.
- `GET/PATCH /notification-settings`.
- `POST /notifications/test` (dev/staging only).

**AI analysis history**
- `GET /emails/{id}/ai/analyses`.
- `GET /ai/analyses/{id}`.
- `POST /ai/analyses/batch` (consent-gated, quota-limited).

**Academic intelligence**
- `GET /intelligence/academic` — courses, assignments, exams, deadlines.
- `GET /intelligence/academic/courses`.
- `POST /intelligence/academic/courses` — manual course mapping.

**Job/internship intelligence**
- `GET /intelligence/jobs` — applications, interviews, offers.
- `GET /intelligence/jobs/{id}`.
- `PATCH /intelligence/jobs/{id}` — status.

**Operations**
- `GET /health/live`.
- `GET /health/ready`.
- `GET /accounts/{id}/sync-state`.
- `POST /accounts/{id}/sync/cancel`.
- `GET /audit-events` (user-facing, paginated).

### 7.4 API conventions to adopt now

- `202 Accepted` + `Location: /jobs/{id}` for asynchronous work.
- `Idempotency-Key` header for sync, analyze, extract, and notification test.
- Cursor pagination for large collections; keep page/pageSize for backward compatibility.
- `Cache-Control: no-store` on any transient content response.
- Consistent error envelope: `{error, detail}`; use `validation_error` for schema failures.
- Add `request_id` to responses/logs for tracing.
- Version new breaking behavior under `/api/v2`; do not break `/api/v1` clients.

---

## 8. Future feature dependency diagram

```mermaid
graph TD
    A[User + Auth + Session] --> B[Preferences + Consent]
    A --> C[Gmail OAuth + Account]
    C --> D[Metadata Sync]
    D --> E[Normalization + Dedup]
    E --> F[Rules Classification]
    B --> G[Controlled Content Retrieval]
    E --> G
    G --> H[AI Analysis]
    B --> H
    F --> I[Deadline Extraction]
    G --> I
    H --> I
    F --> J[Academic Intelligence]
    I --> J
    F --> K[Job/Internship Intelligence]
    I --> K
    I --> L[Reminders]
    B --> L
    L --> M[Notifications]
    F --> N[Analytics]
    I --> N
    J --> N
    K --> N
    D --> N
    A --> O[Audit + Privacy]
    F --> O
    H --> O
    M --> O
```

### Dependency table

| Feature | Hard dependencies | Soft dependencies | Data produced |
| --- | --- | --- | --- |
| Gmail sync | OAuth/account, job runner | Cursor/incremental | `email_messages`, `sync_events` |
| Email processing | Sync, normalization | Content consent | Normalized text (transient), `content_hash` |
| Classification | Processed metadata, rules engine | Content text | `classifications`, `classification_runs` |
| AI analysis | Consent, provider, minimized input | Content retrieval | `ai_analyses` |
| Deadline extraction | Classification, rules/AI | Content retrieval | `deadlines` |
| Academic intelligence | Classification, deadlines, course mapping | AI | `academic_profiles`, derived views |
| Job/internship intelligence | Classification, deadlines, application tracking | AI | `job_applications`, derived views |
| Notifications | Deadlines/reminders, preferences, channel | Delivery provider | `notifications`, `notification_deliveries` |
| Analytics | Classification, deadlines, feedback, sync events | Caching | Aggregates/read models |

### Critical path

`Auth -> Gmail OAuth -> Sync -> Normalization -> Rules -> Deadlines -> Reminders -> Notifications`

AI and intelligence features are **side branches** and must not block the critical path. This preserves the product’s usefulness if AI is never enabled.

---

## 9. Prioritized implementation sequence

### Phase 0 — Verification and foundations (1–2 weeks)

- Add `psycopg` and a PostgreSQL CI lane.
- Run `alembic upgrade head` + full test suite on PostgreSQL.
- Add migration round-trip tests.
- Add `jobs` table and a minimal worker skeleton (no handlers yet).
- Add `/health/live` and `/health/ready`.
- Add structured logging with `request_id`.
- Fix the stale OAuth README.
- **Exit:** PostgreSQL green in CI; worker starts and idles; readiness checks DB.

### Phase 1 — Durable Gmail sync (1–2 weeks)

- Move sync into `gmail.sync` jobs; keep a synchronous dev mode.
- Add per-account advisory lock.
- Add `historyId`/cursor and incremental sync.
- Add retry/backoff for 429/5xx and `needs_reconnect` for 401.
- Add `sync_state` and machine-readable `sync_events`.
- **Exit:** sync survives restarts; incremental sync imports new mail; failures retry; UI can poll job status.

### Phase 2 — SQL querying and normalization (1–2 weeks)

- Push email filters/sort/pagination into SQL; add indexes.
- Add `rfc_message_id`, `content_hash`, `normalized_subject`, `label_ids`.
- Add normalization helpers (subject prefixes, address parsing) without body storage.
- Move analytics to SQL aggregates or cached counters.
- **Exit:** list/analytics latency is stable at 10k+ messages; duplicate detection works.

### Phase 3 — Consent and controlled content (2 weeks)

- Add purpose-specific consent records and API.
- Add `content_fetch_events` audit.
- Implement `EmailContentService` with in-memory normalization and no persistence.
- Add a kill switch and per-user rate limits.
- **Exit:** a user can explicitly process one message; no body is stored; audit records the fact of processing.

### Phase 4 — Deadlines and reminders (2 weeks)

- Add `deadlines` and `reminders`.
- Extract deadlines from rules; optional AI extraction after consent.
- Add deadline APIs and reminder scheduling.
- **Exit:** deadlines appear, can be completed/dismissed, and generate pending reminders.

### Phase 5 — Notifications (2 weeks)

- Add `notifications` + `notification_deliveries` (outbox).
- Implement in-app notifications first.
- Add a transactional email provider decision and adapter.
- Respect preferences, quiet hours, and timezone.
- **Exit:** in-app notifications are durable; email delivery is provider-backed and retryable.

### Phase 6 — AI records and provider decision (deferred)

- Add `ai_analyses` persistence.
- Implement a provider adapter behind the existing protocol.
- Add redaction/minimization, timeout, cost caps, and consent checks.
- Keep rules authoritative and `applied=false`.
- **Exit:** AI analyses are auditable; no external call occurs without consent; quality is measured.

### Phase 7 — Academic and career intelligence (after Phase 4)

- Add course/application tracking tables.
- Derive academic and job views from classifications and deadlines.
- Add dashboards and filters.
- **Exit:** users can see assignments/exams and job applications with deadlines.

### Phase 8 — Analytics expansion

- Add time-range analytics, per-category trends, and notification engagement.
- Add read models/materialized views if needed.
- **Exit:** analytics are fast and cover the new domains.

### Sequencing rationale

- PostgreSQL and jobs first: every later phase depends on durable execution.
- Sync before content: metadata is the safe default.
- Content before AI: AI needs a consent and minimization pipeline.
- Deadlines before notifications: notifications need something to notify about.
- AI last: it is optional and privacy-sensitive.
- Intelligence after deadlines: it depends on structured dates and categories.

---

## 10. Technical risks and decisions requiring product-owner approval

| # | Decision / risk | Options | Recommendation | Approval needed |
| --- | --- | --- | --- | --- |
| 1 | Managed PostgreSQL | Supabase vs Neon vs RDS vs self-hosted | Supabase Postgres is suitable; verify pooler/migration behavior | Yes |
| 2 | Auth ownership | Keep FastAPI auth vs Supabase Auth | Keep FastAPI auth; revisit only for social/MFA needs | Yes |
| 3 | Browser DB access | Backend-only vs direct Supabase client | Backend-only; no service key in the browser | Yes |
| 4 | Body retrieval consent | Per-user global vs per-message explicit | Per-message explicit with a global kill switch | Yes |
| 5 | Body retention | None vs short TTL cache vs object storage | None by default; optional 5–15 min encrypted cache | Yes |
| 6 | AI provider | None/mock vs external | Keep mock until a privacy/cost review selects a provider | Yes |
| 7 | AI authority | Advisory vs applied | Advisory; rules remain authoritative | Yes |
| 8 | Notification channels | In-app vs email vs push | In-app first; email after a provider decision | Yes |
| 9 | Deadline semantics | Date-only vs timestamp | Store both; require timezone for timestamps | Yes |
| 10 | Background queue | DB-backed vs Redis vs Celery | DB-backed for the portfolio; document the scale path | Yes |
| 11 | Retention policy | Per-table TTL vs indefinite | Define TTLs for sessions, audit, jobs, AI outputs, notifications | Yes |
| 12 | Full account deletion | Keep audit vs delete everything | Provide explicit full deletion; retain only legally required audit | Yes |
| 13 | Multi-worker rate limits | Per-process vs shared store | Per-process now; Redis when multi-worker | Yes |
| 14 | Native UUID migration | Keep `String(36)` vs `UUID` | Keep `String(36)` for Module 1 | No (technical) |
| 15 | Classification history | Mutate vs append-only runs | Add `classification_runs` for auditability | Yes |
| 16 | Attachment handling | Metadata only vs download | Metadata only | Yes |
| 17 | Gmail real-time | Polling vs `users.watch` | Polling now; watch later | Yes |
| 18 | Data residency | Region choice | Choose based on user base and policy | Yes |
| 19 | Observability stack | Logs only vs metrics/tracing | Add structured logs + basic metrics first | Yes |
| 20 | Export format | JSON vs CSV/zip | Keep JSON; add async export for large accounts | Yes |

### Risk register

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| PostgreSQL migration exposes type/timezone bugs | Medium | High | CI lane, migration tests, `as_utc` coverage |
| Gmail quota/rate limits during sync | High | Medium | Backoff, per-account locks, incremental sync |
| Body retrieval leaks into logs/DB | Low if designed | High | No-store, no logging, audit-only, tests |
| AI provider leaks content | Low until enabled | High | Consent, minimization, redaction, provider review |
| Notification duplicates | Medium | Medium | Outbox + `dedupe_key` |
| Job queue starvation | Medium | Medium | Fair scheduling, per-user limits, metrics |
| Supabase connection limits | Medium | Medium | Pool sizing, pooler, load test |
| RLS/auth confusion | Medium | High | Keep one enforcement point; no browser DB access |
| Scope creep into frontend redesign | High | Medium | Keep Module 1 backend-only |

---

## Appendix A — Readiness scorecard

| Area | Current | Target for Module 1 | Status |
| --- | --- | --- | --- |
| Auth and sessions | Strong | Preserve, add verification/MFA later | Ready |
| Gmail OAuth | Strong (mocked) | Live verification | Needs verification |
| Metadata sync | Functional | Durable + incremental | Needs work |
| PostgreSQL | Configured, unverified | CI-verified | Blocker |
| Email querying | In-memory | SQL-level | Needs work |
| Classification | Strong | Preserve, add run history | Ready |
| AI | Mock, advisory | Persist analyses, provider decision | Deferred |
| Deadlines | String field | First-class table | Needs work |
| Notifications | Preferences only | Durable outbox + delivery | Needs work |
| Background jobs | None | DB-backed worker | Blocker |
| Observability | Minimal | Logs + metrics | Needs work |
| Privacy controls | Good | Purpose-specific consent + retention | Needs work |

## Appendix B — Explicit non-goals for Module 1

- No source-code changes.
- No dependency installation.
- No Supabase migration.
- No auth migration.
- No email-body storage.
- No external AI provider.
- No frontend redesign.
- No deployment.
- No microservices.

Implementation begins only after explicit approval.
