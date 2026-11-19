# 04 — Database, ERD, and Migrations

## Engine and session management

- ORM: SQLAlchemy 2.0 (`DeclarativeBase` in `app/db/base.py`).
- Default URL: `sqlite:///./smartmail.db` (`app/core/config.py`).
- Production target: PostgreSQL via `postgresql+psycopg://...` (documented, **not verified** in this audit).
- SQLite-specific behavior: `check_same_thread=False` and `PRAGMA foreign_keys=ON` on connect (`app/db/session.py`).
- Sessions: `SessionLocal` with `autoflush=False`, `autocommit=False`; `get_db()` closes in `finally`.
- Development/test startup calls `Base.metadata.create_all`; staging/production rely on Alembic.

## Entity-relationship diagram

```mermaid
erDiagram
    users ||--o{ email_accounts : owns
    users ||--|| user_preferences : has
    users ||--o{ user_sessions : authenticates
    users ||--o{ consent_records : records
    users ||--o{ audit_events : generates
    users ||--o{ feedback : submits

    email_accounts ||--o{ email_messages : contains
    email_accounts ||--o{ sync_events : logs

    email_messages ||--|| classifications : computed_as
    email_messages ||--o| classification_overrides : corrected_by
    email_messages ||--o{ feedback : receives

    users {
      string id PK
      string display_name
      string email UK
      string password_hash
      string auth_provider
      string google_sub UK
      string status
      bool is_demo
      string password_reset_nonce_hash
      datetime password_reset_nonce_expires_at
      datetime created_at
      datetime updated_at
    }
    email_accounts {
      string id PK
      string user_id FK
      string provider
      string provider_account_id
      string status
      json granted_scopes
      text encrypted_refresh_token
      datetime last_synced_at
      datetime created_at
      datetime updated_at
    }
    email_messages {
      string id PK
      string account_id FK
      string provider_message_id
      string thread_id
      string from_name
      string from_address
      json to_json
      string subject
      text snippet
      datetime received_at
      bool is_unread
      bool has_attachments
      datetime created_at
    }
    classifications {
      string id PK
      string email_id FK_UK
      string category
      string priority
      float confidence
      text explanation
      string suggested_action
      string detected_deadline
      bool needs_review
      string classifier_version
      datetime classified_at
      datetime updated_at
    }
    classification_overrides {
      string id PK
      string email_id FK_UK
      string category
      string priority
      string verdict
      datetime updated_at
    }
    feedback {
      string id PK
      string email_id FK
      string user_id FK
      string verdict
      datetime created_at
    }
    user_preferences {
      string id PK
      string user_id FK_UK
      string default_view
      string theme
      float review_threshold
      bool ai_consent
      json notifications
      int sync_interval_minutes
      datetime updated_at
    }
    user_sessions {
      string id PK
      string user_id FK
      string label
      datetime created_at
      datetime expires_at
      datetime revoked_at
    }
    consent_records {
      string id PK
      string user_id FK
      string consent_type
      string version
      bool granted
      datetime created_at
    }
    audit_events {
      string id PK
      string user_id FK
      string action
      string target
      json meta
      datetime created_at
    }
    sync_events {
      string id PK
      string account_id FK
      string status
      text message
      int added
      datetime created_at
    }
```

## Table reference

### `users`

| Column | Type | Constraints / default | Notes |
| --- | --- | --- | --- |
| `id` | String(36) | PK, UUID default | |
| `display_name` | String(120) | NOT NULL | |
| `email` | String(320) | NOT NULL, UNIQUE, indexed | Lowercased on registration |
| `password_hash` | String(255) | NULL | Argon2id; NULL for demo/OAuth-only users |
| `auth_provider` | String(20) | NOT NULL, default `password` | Demo user uses `google` |
| `google_sub` | String(64) | UNIQUE, NULL | Present but **not populated by the current OAuth flow** |
| `status` | String(20) | NOT NULL, default `active` | Auth requires `active` |
| `is_demo` | Boolean | NOT NULL, default false | |
| `password_reset_nonce_hash` | String(64) | NULL | SHA-256 of the reset nonce |
| `password_reset_nonce_expires_at` | DateTime(tz) | NULL | Reset TTL |
| `created_at` / `updated_at` | DateTime(tz) | defaults/`onupdate` | |

### `email_accounts`

| Column | Type | Constraints / default |
| --- | --- | --- |
| `id` | String(36) | PK |
| `user_id` | String(36) | FK `users.id` ON DELETE CASCADE, indexed |
| `provider` | String(20) | default `gmail` |
| `provider_account_id` | String(320) | mailbox address |
| `status` | String(20) | `connected` / `disconnected` |
| `granted_scopes` | JSON | default `[]` |
| `encrypted_refresh_token` | Text | NULL in demo; encrypted in real flow |
| `last_synced_at` | DateTime(tz) | NULL |
| `created_at` / `updated_at` | DateTime(tz) | |

Unique: `(user_id, provider, provider_account_id)` → `uq_account_identity`.

### `email_messages`

Metadata only. **There is no body column.**

| Column | Type | Constraints |
| --- | --- | --- |
| `id` | String(36) | PK |
| `account_id` | String(36) | FK `email_accounts.id` CASCADE, indexed |
| `provider_message_id` | String(128) | part of unique key |
| `thread_id` | String(128) | NULL |
| `from_name` | String(200) | default `""` |
| `from_address` | String(320) | default `""` |
| `to_json` | JSON | default `[]` |
| `subject` | String(500) | default `""` |
| `snippet` | Text | short preview only |
| `received_at` | DateTime(tz) | NOT NULL, indexed |
| `is_unread` | Boolean | default false |
| `has_attachments` | Boolean | default false |
| `created_at` | DateTime(tz) | |

Unique: `(account_id, provider_message_id)` → `uq_message_identity`.

### `classifications`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | String(36) | PK |
| `email_id` | String(36) | FK CASCADE, **UNIQUE**, indexed |
| `category` | String(40) | one of 11 categories |
| `priority` | String(10) | NULL = not applicable; never GREEN for bulk |
| `confidence` | Float | heuristic 0–1 |
| `explanation` | Text | human-readable |
| `suggested_action` | String(300) | |
| `detected_deadline` | String(10) | ISO date or NULL |
| `needs_review` | Boolean | |
| `classifier_version` | String(40) | default `rules-1.0.0` |
| `classified_at` / `updated_at` | DateTime(tz) | |

### `classification_overrides`

One row per corrected email. Holds the user’s effective values.

| Column | Type | Notes |
| --- | --- | --- |
| `id` | String(36) | PK |
| `email_id` | String(36) | FK CASCADE, **UNIQUE**, indexed |
| `category` | String(40) | required |
| `priority` | String(10) | NULL allowed |
| `verdict` | String(20) | `correct` / `incorrect` / NULL |
| `updated_at` | DateTime(tz) | |

### `feedback`

Append-only feedback log. Multiple rows per email are possible.

| Column | Type | Notes |
| --- | --- | --- |
| `id` | String(36) | PK |
| `email_id` | String(36) | FK CASCADE, indexed |
| `user_id` | String(36) | FK CASCADE, indexed |
| `verdict` | String(20) | `correct` / `incorrect` |
| `created_at` | DateTime(tz) | |

### `user_preferences`

| Column | Type | Default |
| --- | --- | --- |
| `id` | String(36) | PK |
| `user_id` | String(36) | FK CASCADE, UNIQUE, indexed |
| `default_view` | String(20) | `priority` |
| `theme` | String(20) | `light` |
| `review_threshold` | Float | `0.55` |
| `ai_consent` | Boolean | `false` |
| `notifications` | JSON | `{emailDigest, highPriorityPush, reviewReminders}` all true |
| `sync_interval_minutes` | Integer | `30` |
| `updated_at` | DateTime(tz) | |

### `user_sessions`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | String(36) | PK; equals JWT `jti` |
| `user_id` | String(36) | FK CASCADE, indexed |
| `label` | String(255) | first 255 chars of User-Agent |
| `created_at` | DateTime(tz) | |
| `expires_at` | DateTime(tz) | NOT NULL |
| `revoked_at` | DateTime(tz) | NULL while active |

### `consent_records`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | String(36) | PK |
| `user_id` | String(36) | FK CASCADE, indexed |
| `consent_type` | String(40) | `ai_processing` |
| `version` | String(20) | `1.0` |
| `granted` | Boolean | |
| `created_at` | DateTime(tz) | |

### `audit_events`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | String(36) | PK |
| `user_id` | String(36) | FK `SET NULL`, nullable, indexed? (model has no index on user_id; created_at indexed) |
| `action` | String(60) | e.g. `auth.login`, `account.sync` |
| `target` | String(120) | nullable |
| `meta` | JSON | default `{}` |
| `created_at` | DateTime(tz) | indexed |

### `sync_events`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | String(36) | PK |
| `account_id` | String(36) | FK CASCADE, indexed |
| `status` | String(20) | `success` / `partial` / `error` |
| `message` | Text | |
| `added` | Integer | |
| `created_at` | DateTime(tz) | indexed |

## Indexes and constraints

- `users.email` unique index.
- `users.google_sub` unique.
- `email_accounts.user_id` index; unique identity tuple.
- `email_messages.account_id` and `received_at` indexes; unique message identity.
- `classifications.email_id` unique index.
- `classification_overrides.email_id` unique index.
- `feedback.email_id`, `feedback.user_id` indexes.
- `user_preferences.user_id` unique index.
- `user_sessions.user_id` index.
- `consent_records.user_id` index.
- `audit_events.created_at` index.
- `sync_events.account_id`, `sync_events.created_at` indexes.

No database-level `CHECK` constraints enforce category, priority, status, verdict, or provider values; validation is application-level only.

## Cascade behavior

- Deleting a `users` row cascades to accounts, messages, classifications, overrides, feedback, preferences, sessions, consent records, and sync events.
- `audit_events.user_id` uses `ON DELETE SET NULL` so audit history survives user deletion.
- Deleting an `email_accounts` row cascades to its messages, classifications, overrides, feedback, and sync events.
- `DELETE /data` deletes the user’s `email_accounts` rows (and therefore mail data) but **retains** the user, sessions, consent records, and audit events.

## Migration history

| Revision | Down revision | Summary |
| --- | --- | --- |
| `3820e7a8db00` | — | Initial schema: users, audit_events, consent_records, email_accounts, user_preferences, email_messages, sync_events, classification_overrides, classifications, feedback |
| `b2f1a3c4d5e6` | `3820e7a8db00` | Adds `user_sessions` table and `users.password_reset_nonce_hash` / `_expires_at` |

`migrations/env.py` uses `compare_type=True` and batch mode for SQLite. The migrations and models are consistent as of this audit.

## PostgreSQL status

PostgreSQL is the documented production target and the config validates a non-default `DATABASE_URL` outside development. However:

- No PostgreSQL instance was started during this audit.
- No migration was run against PostgreSQL.
- JSON columns, timezone-aware datetimes, and batch migration behavior were not verified on PostgreSQL.
- The `psycopg` driver is **not** listed in `backend/pyproject.toml` dependencies; the `.env.example` references `postgresql+psycopg://`, so the driver must be installed separately before PostgreSQL can be used.

**Conclusion:** PostgreSQL compatibility is **unverified**.
