# Data model & migrations

SQLAlchemy 2.0 ORM models live in `backend/app/models/`. Schema changes are
managed with **Alembic** (`backend/migrations/`).

## Tables

| Table | Purpose | Notes |
| --- | --- | --- |
| `users` | Account identity | `password_hash` (Argon2id, nullable for OAuth), `auth_provider`, `is_demo`, unique `email`, unique `google_sub`; `password_reset_nonce_hash` + `password_reset_nonce_expires_at` (single-use reset nonce) |
| `email_accounts` | Connected mailboxes | unique `(user_id, provider, provider_account_id)`; `encrypted_refresh_token`; `granted_scopes` (JSON) |
| `email_messages` | Message **metadata only** | unique `(account_id, provider_message_id)`; stores `from_name/from_address`, `subject`, `snippet`, `received_at`, flags. **No body column.** |
| `classifications` | Computed classification (one per email) | `category`, `priority` (NULL = not applicable), `confidence`, `explanation`, `suggested_action`, `detected_deadline`, `needs_review`, `classifier_version` |
| `classification_overrides` | User manual corrections (one per email) | effective values take precedence; deleting restores the computed result |
| `feedback` | Append-only feedback log | `verdict` = correct/incorrect |
| `user_preferences` | Per-user settings | `review_threshold`, `ai_consent`, `notifications` (JSON), `sync_interval_minutes` |
| `user_sessions` | Server-side auth sessions | `id` = JWT `jti`; `label`, `expires_at`, `revoked_at`; logout revokes one, password change revokes all |
| `consent_records` | AI-consent audit | versioned grant/revoke events |
| `audit_events` | Security/action log | `action`, `target`, `meta` (JSON) |
| `sync_events` | Mailbox sync history | `status`, `message`, `added` |

Deletes cascade: deleting a user removes their accounts → emails →
classifications/overrides/feedback/sync events.

### Why overrides are separate

`classifications` holds the **computed** result. `classification_overrides`
holds the user's correction; the effective values are the override when present.
This keeps the classifier's output auditable and makes "reset demo data"
a simple delete.

## Entity relationships

```mermaid
erDiagram
    users ||--o{ email_accounts : owns
    users ||--|| user_preferences : has
    users ||--o{ user_sessions : authenticates
    users ||--o{ consent_records : records
    users ||--o{ audit_events : generates
    email_accounts ||--o{ email_messages : contains
    email_accounts ||--o{ sync_events : logs
    email_messages ||--|| classifications : "classified by"
    email_messages ||--o| classification_overrides : "corrected by"
    email_messages ||--o{ feedback : "receives"
```

## Running migrations

```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head        # apply
.\.venv\Scripts\python.exe -m alembic revision --autogenerate -m "message"  # new
.\.venv\Scripts\python.exe -m alembic current             # show head
.\.venv\Scripts\python.exe -m alembic downgrade -1        # roll back one
```

In `development` the app also calls `create_all` on startup for convenience;
production relies solely on `alembic upgrade head`.

## Database engines

- **Development / zero-config:** SQLite (`DATABASE_URL=sqlite:///./smartmail.db`).
- **Production:** PostgreSQL via `DATABASE_URL=postgresql+psycopg://user:pass@host:5432/smartmail`.

SQLite is used because Docker/PostgreSQL are not installed in this environment.
To move to PostgreSQL:

1. `py -m pip install "psycopg[binary]"` (add to `pyproject.toml`).
2. Create the database and set `DATABASE_URL` accordingly.
3. Run `alembic upgrade head`.

The models and migrations are engine-agnostic; no schema changes are required.
