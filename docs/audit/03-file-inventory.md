# 03 — File Inventory

Inventory of the backend source, migrations, tests, and the web contract files relevant to the audit. Generated from the repository tree; `__pycache__` artifacts are omitted.

## Application entry points

| File | Purpose |
| --- | --- |
| `backend/app/main.py` | FastAPI app, lifespan, CORS, exception handlers, router mount, root route |
| `backend/app/__init__.py` | Package marker |
| `backend/app/api/router.py` | Aggregates all route modules under `/api/v1` |
| `backend/app/api/deps.py` | `get_current_user`, `get_current_jti`, `rate_limited` dependency factory |
| `backend/app/api/routes/health.py` | `GET /health` |
| `backend/app/api/routes/auth.py` | Register, login, demo login, logout, sessions, me, password reset |
| `backend/app/api/routes/accounts.py` | List accounts, sync events, Gmail connect/auth-url/callback, disconnect, sync |
| `backend/app/api/routes/emails.py` | List/get emails, classification get/patch, reclassify, feedback, reset demo |
| `backend/app/api/routes/analytics.py` | Dashboard summary and analytics |
| `backend/app/api/routes/preferences.py` | Get/patch preferences, consent recording |
| `backend/app/api/routes/data.py` | Export and delete all mailbox data |
| `backend/app/api/routes/ai.py` | AI status and single-email advisory analysis |

## Core

| File | Purpose |
| --- | --- |
| `backend/app/core/config.py` | `Settings`, environment normalization, production safety validator |
| `backend/app/core/constants.py` | 11 categories, priorities, bulk categories, classifier version, review threshold, `normalize_priority` |
| `backend/app/core/security.py` | Argon2id hashing, JWT encode/decode |
| `backend/app/core/password_policy.py` | 10–200 chars, 3-of-4 character classes |
| `backend/app/core/ratelimit.py` | In-process fixed-window limiter |
| `backend/app/core/client_ip.py` | Trusted-proxy-aware client IP resolution |
| `backend/app/core/time.py` | `utcnow` and `as_utc` normalization |
| `backend/app/core/logging.py` | Minimal logging configuration |

## Database

| File | Purpose |
| --- | --- |
| `backend/app/db/base.py` | SQLAlchemy `DeclarativeBase` |
| `backend/app/db/session.py` | Engine, `SessionLocal`, `get_db`, `init_db`, SQLite FK pragma |

## Models

| File | Tables |
| --- | --- |
| `backend/app/models/user.py` | `users` |
| `backend/app/models/mail.py` | `email_accounts`, `email_messages`, `classifications`, `classification_overrides` |
| `backend/app/models/engagement.py` | `feedback`, `user_preferences`, `consent_records`, `audit_events`, `user_sessions`, `sync_events` |
| `backend/app/models/__init__.py` | Imports all models so metadata is complete |

## Schemas

| File | Models |
| --- | --- |
| `backend/app/schemas/common.py` | `CamelModel`, `to_camel`, generic `Paginated[T]` |
| `backend/app/schemas/auth.py` | `RegisterIn`, `LoginIn`, `PasswordResetIn`, `PasswordResetConfirmIn`, `UserOut`, `TokenOut` |
| `backend/app/schemas/account.py` | `AccountOut`, `SyncResultOut`, `SyncEventOut`, `OAuthStartOut`, `OAuthCompleteIn` |
| `backend/app/schemas/email.py` | `EmailAddressOut`, `ClassificationOut`, `EmailListItemOut`, `EmailOut`, `ClassificationPatchIn`, `FeedbackIn` |
| `backend/app/schemas/analytics.py` | `UpcomingDeadlineOut`, `DashboardSummaryOut`, `AnalyticsOut` and distribution items |
| `backend/app/schemas/ai.py` | `AIStatusOut`, `AIResultOut`, `AIAnalysisOut` |
| `backend/app/schemas/preferences.py` | `Notifications`, `PreferencesOut`, `PreferencesPatch` |

## Services

| File | Purpose |
| --- | --- |
| `backend/app/services/auth_service.py` | Register, authenticate, demo user, password reset, preferences, audit |
| `backend/app/services/session_service.py` | Create/validate/revoke/list server-side sessions |
| `backend/app/services/account_service.py` | Account lifecycle, demo seeding, sync orchestration |
| `backend/app/services/google_oauth.py` | Google auth URL, signed state, code exchange, refresh, revoke, profile |
| `backend/app/services/gmail_client.py` | Read-only Gmail message list + metadata client |
| `backend/app/services/import_service.py` | Idempotent Gmail import + classification |
| `backend/app/services/token_encryption.py` | Fernet encryption with key-versioned ciphertext and key ring |
| `backend/app/services/classification.py` | Pure deterministic rules engine |
| `backend/app/services/email_service.py` | Email queries, filters, overrides, feedback, reclassify, export helpers |
| `backend/app/services/analytics_service.py` | Summary and analytics aggregation |
| `backend/app/services/serializers.py` | ORM → camelCase response dictionaries |
| `backend/app/services/demo_data.py` | Shared fixture loader, token expansion, demo seeds |
| `backend/app/services/ai/providers.py` | Provider protocol, strict schemas, mock provider |
| `backend/app/services/ai/service.py` | Consent gating, AI dispatch, rules-authoritative merge |
| `backend/app/services/ai/__init__.py` | Public AI exports |

## Migrations

| File | Purpose |
| --- | --- |
| `backend/migrations/env.py` | Alembic environment; `compare_type=True`, SQLite batch mode |
| `backend/migrations/script.py.mako` | Revision template |
| `backend/migrations/versions/3820e7a8db00_initial_schema.py` | Initial 11-table schema |
| `backend/migrations/versions/b2f1a3c4d5e6_session_registry_password_reset.py` | Adds `user_sessions` and reset-nonce columns |

## Tests

| File | Focus |
| --- | --- |
| `backend/tests/conftest.py` | Test settings, throwaway SQLite DB, per-test schema reset, rate-limit reset |
| `backend/tests/test_health.py` | Health endpoint |
| `backend/tests/test_auth.py` | Register/login/logout/sessions/password reset |
| `backend/tests/test_isolation.py` | Cross-user ownership isolation |
| `backend/tests/test_accounts.py` | Account listing/connect/disconnect/sync |
| `backend/tests/test_emails.py` | List/detail/filter/pagination/classification/feedback |
| `backend/tests/test_analytics.py` | Summary and analytics totals |
| `backend/tests/test_preferences.py` | Preferences and consent records |
| `backend/tests/test_data.py` | Export and delete |
| `backend/tests/test_classification.py` | Rules engine behavior |
| `backend/tests/test_parity.py` | Shared fixture parity |
| `backend/tests/test_ai.py` | AI consent/status/analysis |
| `backend/tests/test_gmail_integration.py` | OAuth, token encryption, Gmail sync, cap/partial, revocation |
| `backend/tests/test_client_ip.py` | Trusted proxy / forwarded-header behavior |
| `backend/tests/test_datetime_utc.py` | UTC normalization |
| `backend/tests/test_production_config.py` | Production safety validation |
| `backend/tests/test_validation_errors.py` | 422 sanitization |

## Web contract files inspected

| File | Relevance |
| --- | --- |
| `apps/web/src/lib/backend-api.ts` | Backend implementation of the demo API interface |
| `apps/web/src/lib/http.ts` | Base URL, bearer token storage, error parsing |
| `apps/web/src/lib/demo-api.ts` | Demo implementation and interface parity target |
| `apps/web/src/lib/analytics.ts` | Summary/analytics shapes and pagination |
| `apps/web/src/lib/types.ts` | Shared client types |
| `apps/web/src/hooks/queries.ts` | Query keys and data fetching |
| `apps/web/src/pages/Settings.tsx` | Preferences/account/data UI |
| `apps/web/src/pages/OAuthCallback.tsx` | Gmail OAuth callback handling |
| `apps/web/.env.example` | `VITE_API_MODE`, `VITE_API_BASE_URL` |

## Shared fixtures

| File | Use |
| --- | --- |
| `packages/shared/fixtures/demo-emails.json` | Canonical demo dataset |
| `packages/shared/fixtures/classification-cases.json` | Classification parity cases |
| `packages/shared/fixtures/classification-golden.json` | Golden classification outputs |

## Existing project documentation (pre-audit)

| File | Status |
| --- | --- |
| `docs/api.md` | Accurate for the endpoints reviewed; includes auth/session/reset and rate limits |
| `docs/architecture.md` | Accurate conceptual architecture |
| `docs/classification-rules.md` | Documents the rules engine |
| `docs/database.md` | Accurate table/ERD documentation |
| `docs/development-guide.md` | Local setup guidance |
| `docs/security-and-privacy.md` | Security/privacy model |
| `backend/README.md` | **Contains a stale OAuth-stub claim** (see `20-known-limitations.md`) |
