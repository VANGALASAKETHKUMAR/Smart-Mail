# 02 — System Architecture

## Overview

SmartMail AI’s backend is a single FastAPI application. It exposes a versioned JSON API under `/api/v1`, persists to SQLAlchemy-managed SQL databases, and integrates with Google’s Gmail API in read-only mode. The web client can run entirely in demo mode or point at this backend.

```text
┌─────────────────────────────┐        ┌──────────────────────────────┐
│ apps/web (React/Vite)       │        │ apps/mobile (not audited)    │
│  demoApi  ──or──  backendApi│        │                              │
└──────────────┬──────────────┘        └──────────────┬───────────────┘
               │ HTTPS / JSON (Bearer JWT)            │
               ▼                                      ▼
┌─────────────────────────────────────────────────────────────────────┐
│ FastAPI app (app/main.py, version 0.3.0)                            │
│  CORS · 422 sanitizer · HTTP error envelope · /docs                 │
│                                                                     │
│  API layer        app/api/deps.py · app/api/routes/*.py             │
│  Schemas          app/schemas/*.py (camelCase JSON)                 │
│  Services         app/services/*.py (business logic)                │
│  Persistence      app/models/*.py · app/db/*.py                     │
│  Core             config · security · constants · ratelimit · time  │
└───────────────┬───────────────────────────────┬─────────────────────┘
                │                               │
                ▼                               ▼
     ┌────────────────────┐          ┌──────────────────────────────┐
     │ SQL database       │          │ External integrations        │
     │ SQLite (default)   │          │ Google OAuth + Gmail API     │
     │ PostgreSQL (target)│          │ (read-only, metadata only)   │
     └────────────────────┘          └──────────────────────────────┘
```

## Layering

| Layer | Location | Responsibility |
| --- | --- | --- |
| HTTP / API | `app/api/routes/` | Route definitions, status codes, dependency wiring |
| Dependencies | `app/api/deps.py` | Bearer auth, current user, session validation, rate limiting |
| Contracts | `app/schemas/` | Pydantic request/response models; camelCase aliases |
| Serialization | `app/services/serializers.py` | ORM → camelCase dicts; single source of the client contract |
| Business logic | `app/services/` | Auth, sessions, accounts, sync, classification, analytics, AI |
| Domain constants | `app/core/constants.py` | Categories, priorities, bulk categories, thresholds |
| Security | `app/core/security.py`, `password_policy.py` | Argon2id, JWT, password rules |
| Infrastructure | `app/core/config.py`, `db/session.py`, `logging.py` | Settings, engine, session factory, logging |
| Persistence models | `app/models/` | SQLAlchemy 2.0 mapped classes |
| Migrations | `migrations/` | Alembic revisions |

## Application startup

`app/main.py` defines a lifespan context manager:

1. `configure_logging()` runs once.
2. If `settings.production_like` is false (development/test), `init_db()` runs `Base.metadata.create_all()`.
3. In staging/production/unknown environments, table creation is skipped; Alembic is expected to own schema state.
4. The router is mounted at `settings.api_v1_prefix` (`/api/v1`).
5. `GET /` returns service metadata.

This is a deliberate fail-closed design: an unknown `ENVIRONMENT` value is treated as production-like.

## Request lifecycle (authenticated request)

```text
Client
  │  Authorization: Bearer <JWT>
  ▼
CORSMiddleware
  ▼
Route handler
  │  Depends(get_current_user)
  │    ├─ HTTPBearer parses token
  │    ├─ decode_access_token (HS256, secret, exp)
  │    ├─ load User by sub; require status == "active"
  │    └─ session_service.is_active(db, user.id, jti)
  │  Depends(get_db) → Session
  ▼
Service call (ownership-scoped queries)
  ▼
Serializers → camelCase response
```

Authentication is **stateless at the token layer** but **stateful at the session layer**: every request checks the `user_sessions` row matching the token’s `jti`. Revocation therefore takes effect immediately.

## Error handling

Two global handlers in `app/main.py`:

| Handler | Response shape |
| --- | --- |
| `RequestValidationError` | `422 {"error":"validation_error","detail":[{type,loc,msg}]}` |
| `StarletteHTTPException` | `{"error":"http_error","detail": <detail>}` |

The validation handler intentionally strips Pydantic’s `input` and `ctx` fields so passwords, OAuth codes, and other submitted values are never echoed. `HTTPException` raised by routes (401, 403, 404, 409, 422, 429) uses the same envelope.

## Configuration model

`app/core/config.py` uses `pydantic-settings` with `.env` support.

Key properties:

- `environment` is trimmed/lowercased before validation.
- `KNOWN_ENVIRONMENTS = {development, test, staging, production}`.
- `is_debug` is true only for `development` and `test`.
- `production_like` is `not is_debug` — so **staging and typos are production-like**.
- A model validator refuses to boot production-like settings unless:
  - `DEMO_MODE` is false
  - `SECRET_KEY` is non-default and ≥ 32 characters
  - `TOKEN_ENCRYPTION_KEY` is set
  - Google client ID and secret are set
  - rate limiting is enabled
  - `DATABASE_URL` is not the default SQLite path

## Module map

| Package | Modules | Role |
| --- | --- | --- |
| `app/api` | `deps.py`, `router.py`, `routes/{health,auth,accounts,emails,analytics,preferences,data,ai}.py` | HTTP surface |
| `app/core` | `config`, `constants`, `security`, `password_policy`, `ratelimit`, `client_ip`, `logging`, `time` | Cross-cutting concerns |
| `app/db` | `base.py`, `session.py` | Declarative base, engine, session, init |
| `app/models` | `user.py`, `mail.py`, `engagement.py`, `__init__.py` | 12 tables |
| `app/schemas` | `auth`, `account`, `email`, `analytics`, `ai`, `preferences`, `common` | JSON contracts |
| `app/services` | auth/session/account/Gmail/import/classification/email/analytics/serializers/demo/token encryption | Business logic |
| `app/services/ai` | `providers.py`, `service.py` | AI contract + orchestration |
| `migrations` | `env.py`, two revisions | Schema history |

## Key architectural decisions

### 1. Overrides are stored separately from computed classifications
`classifications` holds the engine output. `classification_overrides` holds the user’s correction. Effective values are computed at read time. This keeps the classifier auditable and makes “reset demo data” a delete operation.

### 2. Metadata-only mail storage
`email_messages` has no body column. Gmail sync requests `format=metadata`. `GET /emails/{id}` returns `body: ""`. This is a product-level privacy guarantee, not an incidental omission.

### 3. Rules engine is authoritative
The AI layer never mutates stored classification. On disagreement the rules result is returned as `recommended` and the item is flagged for review.

### 4. Server-side session registry
JWTs carry `jti`; `user_sessions.id` is that value. This enables immediate logout and password-reset invalidation without a token blacklist.

### 5. Demo mode is first-class
`DEMO_MODE=true` seeds a fictional mailbox from a shared fixture. The entire stack runs offline with no Google credentials. Production-like environments must set `DEMO_MODE=false`.

## What the architecture does **not** include

- Message queue, worker process, scheduler, or cron.
- Cache layer (Redis or otherwise).
- Distributed rate limiting.
- Outbound email provider.
- Real AI provider.
- Observability stack (metrics, tracing, structured logs, alerting).
- Service-to-service auth or multi-tenancy beyond per-user ownership.
- File/attachment storage.
- WebSocket/SSE push.
