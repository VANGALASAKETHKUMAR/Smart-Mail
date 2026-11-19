# Backend Module 1 — Code Walkthrough (Part 1)
## Application shell, API, core, database, models, and schemas

**Purpose:** explain the backend code line by line for study and review.
**How to read this:** line ranges are inclusive and refer to the current files. Adjacent lines that do one thing (a docstring, an import block, a constant tuple) are explained together; every executable statement is covered. Blank lines are omitted. If you edit a file, line numbers may shift.
**Companion:** [backend-module-1-code-walkthrough-services.md](backend-module-1-code-walkthrough-services.md) covers services, migrations, configuration files, and tests.
**Status:** documentation only; no code was changed.

---

## Runtime map

```text
main.py
  -> api/router.py
      -> api/routes/{health,auth,accounts,emails,analytics,preferences,data,ai}.py
          -> api/deps.py (DB, auth, rate limit)
          -> services/* (business logic)
              -> models/* (SQLAlchemy)
                  -> db/session.py (engine)
```

The API layer translates HTTP to service calls. Services own business rules and commits. Models describe persistence. Schemas describe the wire contract. Core contains cross-cutting utilities.

---

## 1. `app/main.py` — 82 lines

**Lines 1–4 — module docstring.** Explains the development run command (`uvicorn app.main:app --reload --port 8000`). It is documentation only.

**Line 6 — `from __future__ import annotations`.** Makes all annotations lazy strings. This allows modern union syntax (`str | None`) on Python 3.11 and avoids import cycles in type hints.

**Lines 8–15 — imports.**
- `asynccontextmanager` turns the lifespan generator into an async context manager.
- `FastAPI`, `Request` are the app and request types.
- `RequestValidationError` is FastAPI’s schema-validation exception.
- `CORSMiddleware` handles browser cross-origin rules.
- `JSONResponse` lets the custom handlers return exact JSON.
- `StarletteHTTPException` is the base HTTP exception FastAPI raises.
- `api_router` aggregates all feature routes.
- `settings` is the cached configuration object.
- `configure_logging` sets up logging once.

**Lines 18–20 — `@asynccontextmanager`.** Marks `lifespan` as an async context manager that runs startup code before `yield` and shutdown code after it.

**Lines 23–32 — `lifespan(_app)`.**
- Line 24 calls `configure_logging()` once at startup.
- Lines 25–31 are the important safety rule: only when `settings.production_like` is false (development/test) does it import and call `init_db()`. Production, staging, and unknown environments must use Alembic. The local import avoids importing the DB engine at module import time.
- Line 32 `yield` hands control to the running app. There is no shutdown cleanup yet.

**Lines 34–40 — `app = FastAPI(...)`.**
- `title` and `version="0.3.0"` populate OpenAPI metadata.
- `description` states the product intent.
- `lifespan=lifespan` wires the startup hook.
- `app` is the ASGI application object.

**Lines 42–46 — CORS middleware.**
- `allow_origins=settings.cors_origin_list` restricts browser origins.
- `allow_credentials=True` permits cookies/authorization if the browser sends them. The API currently uses bearer tokens, so this is permissive but not relied on.
- `allow_methods=["*"]` and `allow_headers=["*"]` keep the API flexible for the web client. Tighten in production if needed.

**Line 48 — `app.include_router(api_router, prefix=settings.api_v1_prefix)`.** Mounts every route under `/api/v1`.

**Lines 51–54 — root endpoint.** `GET /` returns the service name, the docs path, and the health path. It is a discoverability endpoint, not a readiness probe.

**Lines 57–73 — `validation_exception_handler`.**
- The docstring explains why raw input is stripped: Pydantic errors can include the submitted password in `input` and internal details in `ctx`.
- Lines 68–71 build a new list containing only `type`, `loc`, and `msg` when present. This is the privacy-preserving error shape.
- Lines 72–75 return HTTP 422 with `{"error": "validation_error", "detail": [...]}`.
- This handler applies to every request-body, query, and path validation failure.

**Lines 76–82 — `http_exception_handler`.**
- Receives any `StarletteHTTPException`.
- Returns the same status code, a body `{"error": "http_error", "detail": exc.detail}`, and forwards `exc.headers` when present. The header forwarding is what makes `Retry-After` on 429 work.
- This gives clients one consistent error envelope.

---

## 2. `app/__init__.py` — 3 lines

A package marker and docstring. No runtime behavior. It makes `app` importable as a package.

---

## 3. `app/api/router.py` — 17 lines

**Lines 1–7 — imports.** Pulls in the eight route modules: accounts, ai, analytics, auth, data, emails, health, preferences.

**Line 9 — `api_router = APIRouter()`.** Creates an empty router. No prefix here; `main.py` adds `/api/v1`.

**Lines 10–17 — `include_router` calls.** Order is mostly cosmetic for OpenAPI grouping. `health` is first, then auth, accounts, emails, analytics, preferences, data, ai. Each module owns its own prefix and tags.

---

## 4. `app/api/deps.py` — 102 lines

**Lines 1–15 — imports.** FastAPI dependencies, bearer security, SQLAlchemy `select`, `Session`, client IP resolver, settings, limiter, token decoder, DB dependency, `User`, session service.

**Line 17 — `_bearer = HTTPBearer(auto_error=False)`.** Declares bearer auth but does not automatically raise on a missing header. This lets the code return a consistent 401 instead of FastAPI’s default 403.

**Lines 21–27 — `_too_many_requests(retry_after)`.**
- Builds a fresh `HTTPException` each call. The comment explains why: exception instances should not be shared/mutated across concurrent requests.
- Status 429, a friendly detail, and a `Retry-After` header.

**Lines 30–48 — `get_current_user`.**
- Line 31–33: reads the `HTTPAuthorizationCredentials` dependency.
- Lines 34–35: if missing or empty, raise 401 “Not authenticated”.
- Line 36: `decode_access_token` verifies signature and expiry.
- Lines 37–38: require a `sub` claim; otherwise 401 “Invalid or expired token”.
- Lines 39–41: load the user by id with `select(...).scalar_one_or_none()`.
- Lines 42–43: reject missing users and non-active users.
- Line 44: read `jti` (the session id).
- Lines 45–48: require a string `jti` and an active session row via `session_service.is_active`. This is the key difference from a purely stateless JWT: logout and password reset take effect immediately.
- Line 49 returns the `User` ORM object.

**Lines 50–61 — `get_current_jti`.**
- Same bearer dependency, but returns only the session id.
- Returns `None` when there is no token, the token is invalid, or `jti` is not a string.
- Used by logout and session listing to mark the current session.

**Lines 63–102 — `rate_limited(scope, limit, window_seconds, authenticated=False)`.**
- The docstring explains the keying policy: anonymous scopes key by client IP; authenticated scopes key by user id plus scope.
- **Authenticated branch (lines 72–87):** defines `authenticated_dependency(request, current=Depends(get_current_user))`. If rate limiting is disabled, it returns immediately. Otherwise it calls `limiter.allow(f"{scope}:{current.id}", ...)`. On denial it raises the 429 helper. Note that the auth dependency runs first, so an unauthenticated request gets 401 before rate limiting.
- **Anonymous branch (lines 89–102):** defines `anonymous_dependency(request)`. It resolves the client IP through `resolve_client_ip(request, settings.trusted_proxy_networks)` so spoofed `X-Forwarded-For` is ignored unless the peer is a trusted proxy. It then applies the same limiter and 429 helper.
- The function returns the chosen dependency, which FastAPI calls per request.

---

## 5. `app/api/routes/health.py` — 14 lines

**Lines 1–6 — imports.** `APIRouter` and `settings`.

**Line 8 — `router = APIRouter(tags=["health"])`.** No prefix, so the path is `/health` under `/api/v1`.

**Lines 11–14 — `health()`.** Returns `{"status": "ok", "service": settings.app_name, "environment": settings.environment}`. It does not check the database, queue, or external providers. A readiness probe is a future addition.

---

## 6. `app/api/routes/auth.py` — 190 lines

**Lines 1–5 — docstring.** States the model: stateless JWTs bound to server-side sessions; logout revokes one; password change revokes all.

**Lines 7–27 — imports.** FastAPI, SQLAlchemy, dependencies, settings, token creation, DB, `User`, auth schemas, auth/serializer/session services, and the duplicate-email exception.

**Line 29 — `router = APIRouter(prefix="/auth", tags=["auth"])`.** All routes below are under `/api/v1/auth`.

**Lines 31–32 — `_client_label(request)`.** Returns the `User-Agent` header truncated to 255 characters. This becomes the session label shown in the device list. It is not trusted for security decisions.

**Lines 35–44 — `_token_response(db, user, request)`.**
- Line 36 creates a new `UserSession` with the user id and client label.
- Line 37 commits. The comment explains why: `get_db` closes without committing, so the session row must be persisted before the next request. This is a deliberate transaction boundary.
- Lines 38–42 return the camelCase token payload: `accessToken`, `tokenType`, and the serialized user. The token embeds the session id as `jti`.

**Lines 47–55 — `_session_out(session, current_id)`.**
- Builds the API shape for one session: `id`, `label`, `createdAt`, `expiresAt`, `revokedAt`, and `current` (true when the id matches the request’s `jti`).
- Uses `serializers.iso` for consistent UTC `Z` timestamps.

**Lines 58–70 — `POST /register`.**
- Response model `TokenOut`, status 201.
- Depends on `get_db` and `rate_limited("register", 10, 3600)` (10 attempts per hour per IP).
- Calls `auth_service.register_user`.
- Catches `EmailAlreadyRegisteredError` and returns 409 “Email already registered”. This does reveal account existence; a future privacy improvement could return a neutral response.
- Returns `_token_response`, so registration logs the user in immediately.

**Lines 72–87 — `POST /login`.**
- Depends on `rate_limited("login", 20, 300)` (20 per 5 minutes per IP).
- Calls `auth_service.authenticate`.
- On failure, records an audit event with `user_id=None`, target = submitted email, commits, and raises 401 “Invalid credentials”. Recording failures supports abuse detection.
- On success, records `auth.login` and commits.
- Returns a fresh token/session.

**Lines 89–99 — `POST /demo`.**
- Rate limited 20 per 5 minutes.
- If `settings.demo_mode` is false, returns 403 “Demo mode disabled”. This is the runtime guard; the config validator also prevents demo mode in production-like environments.
- `get_or_create_demo_user` creates the fictional demo user once.
- Returns a token/session. No password is required by design.

**Lines 102–115 — `POST /logout`.**
- Status 204, returns an empty `Response`.
- Requires a valid user and reads the current `jti`.
- If a `jti` exists, `session_service.revoke` marks that session revoked. The JWT itself is still cryptographically valid, but `get_current_user` will reject it because the session is revoked.
- Records `auth.logout`, commits, returns 204.

**Lines 118–126 — `GET /sessions`.**
- Requires auth.
- Returns `_session_out` for every session belonging to the user, newest first (ordering is in `session_service.list_sessions`).
- `current` is computed from the request’s `jti`.

**Lines 128–139 — `DELETE /sessions/{session_id}`.**
- Requires auth.
- Calls `session_service.revoke(db, current.id, session_id)`.
- If it returns false (not found, already revoked, or not owned), returns 404 “Session not found”. Ownership is enforced by the `user_id` filter in the service.
- On success, records an audit event, commits, returns 204. Revoking the current session is allowed and effectively logs the caller out.

**Lines 142–144 — `GET /me`.**
- Requires auth.
- Returns `serializers.user_out(current)`.
- Used by the web client to restore a session from a stored token.

**Lines 147–169 — `POST /password-reset`.**
- Status 202, rate limited 5 per hour per IP.
- Calls `auth_service.issue_password_reset` with the configured TTL.
- Always records an audit event and commits.
- Always returns `{"status": "accepted"}` to avoid account enumeration.
- Lines 166–168: only in development/test (`settings.is_debug`) and only when a token was generated does it include `devResetToken`. Production never returns the token; a real deployment must send it by email (not implemented).
- Unknown, inactive, and passwordless accounts return no token but the same 202.

**Lines 172–190 — `POST /password-reset/confirm`.**
- Response model `TokenOut`, rate limited 5 per hour per IP.
- Calls `auth_service.complete_password_reset`.
- `ValueError` (bad/expired token or weak password) becomes 400 with the message.
- On success, records `auth.password_reset`, commits, and issues a new token/session.
- The service revokes all existing sessions before this point, so other devices are logged out.

---

## 7. `app/api/routes/accounts.py` — 95 lines

**Lines 1–3 — docstring.** Gmail connect/disconnect/sync routes.

**Lines 5–21 — imports.** FastAPI, SQLAlchemy, dependencies, DB, `User`, account schemas, and account/google_oauth/serializer services.

**Line 23 — `router = APIRouter(prefix="/accounts", tags=["accounts"])`.**

**Lines 23–26 — `GET /accounts`.** Requires auth; returns serialized accounts for the current user. Ordering is by `created_at` in the service.

**Lines 28–31 — `GET /accounts/sync-events`.** Requires auth; returns the last 20 sync events across the user’s accounts, serialized. The service joins through `EmailAccount` to enforce ownership.

**Lines 34–41 — `POST /accounts/gmail/connect`.**
- Requires auth and DB.
- Calls `account_service.connect_gmail`.
- `RuntimeError` becomes 400 with the service message. This is the demo seeding path, or an error if real Google is configured and the caller should use OAuth instead.
- Returns the serialized account.

**Lines 43–53 — `POST /accounts/gmail/auth-url`.**
- Requires auth only (no DB).
- Calls `account_service.get_gmail_auth_url`.
- `RuntimeError` (Google not configured) becomes 400.
- Returns `{"authorization_url": url}`. The web client redirects the browser to this URL.

**Lines 55–67 — `POST /accounts/gmail/callback`.**
- Accepts `OAuthCompleteIn` (`code`, `state`).
- Calls `account_service.complete_gmail_oauth`.
- Catches `ValueError` (state mismatch/expiry) and `OAuthError` (Google rejection) and returns 400.
- Returns the connected account. The actual exchange happens server-side.

**Lines 69–80 — `DELETE /accounts/{account_id}`.**
- Requires auth and DB.
- Looks up the account scoped to the user; 404 if missing.
- Calls `disconnect_account`, which marks it disconnected and best-effort revokes the refresh token.
- Returns the updated account (status `disconnected`). Mail data is not deleted here; `DELETE /data` handles that.

**Lines 82–95 — `POST /accounts/{account_id}/sync`.**
- Response `SyncResultOut`.
- Rate limited 6 per minute per authenticated user.
- Ownership-scoped lookup; 404 if missing.
- Calls `account_service.sync_account`.
- `ValueError` (not connected, bad token, Gmail failure) becomes 409 Conflict.
- Returns `{added, status, message}`. This is synchronous today; Module 1 recommends moving it to a job and returning 202.

---

## 8. `app/api/routes/emails.py` — 136 lines

**Lines 1–3 — docstring.** Email, classification, and feedback routes.

**Lines 5–22 — imports.** FastAPI, SQLAlchemy, auth dependency, DB, `User`, pagination schema, email schemas, email service, and `EmailQuery`.

**Line 24 — `router = APIRouter(prefix="/emails", tags=["emails"])`.**

**Lines 25–57 — `GET /emails`.**
- Response model `Paginated[EmailListItemOut]`.
- Query parameters: `search`, `category`, `priority`, `reviewOnly`, `unreadOnly`, `sender`, `dateFrom`, `dateTo`, `sort` (default `newest`), `page` (>=1), `pageSize` (1–100, default 15), and `categories` (comma-separated multi-filter).
- Builds an `EmailQuery` dataclass. Note the name mapping: camelCase HTTP parameters become snake_case dataclass fields.
- `categories` is split on commas, empty entries dropped, and converted to a tuple; `None` means no multi-filter.
- Calls `email_service.list_emails`, which currently loads all owned emails and filters/sorts in Python.
- Returns the paginated envelope.

**Lines 59–62 — `POST /emails/reset-demo`.**
- Requires auth; calls `email_service.reset_overrides`.
- Deletes overrides and feedback for all of the user’s emails, records an audit event, commits.
- Returns 204. It does not delete emails or accounts.

**Lines 65–75 — `GET /emails/{email_id}`.**
- Ownership-scoped lookup; 404 if missing or the account is not connected.
- Returns the full email shape. `body` is always `""` by design.

**Lines 77–87 — `GET /emails/{email_id}/classification`.**
- Same ownership check.
- Returns the effective classification (override wins) via the serializer. If the email somehow has no classification, the serializer path would fail; imports always create one.

**Lines 89–111 — `PATCH /emails/{email_id}/classification`.**
- Accepts `ClassificationPatchIn` (`category`, `priority`, `verdict`).
- Calls `email_service.update_classification`.
- `priority_provided="priority" in payload.model_fields_set` is important: it distinguishes “priority omitted” from “priority explicitly null”, so a client can clear priority.
- `ValueError` (invalid category/priority) becomes 422. Note: because it is raised as `HTTPException(422)`, the envelope is `http_error`, not `validation_error`.
- `None` result means not found -> 404.
- Returns the effective classification.

**Lines 113–124 — `POST /emails/{email_id}/reclassify`.**
- Calls `email_service.reclassify_email`.
- Re-runs the rules engine, updates the stored `Classification`, preserves the override, records an audit event.
- Returns 404 if not found; otherwise the effective classification.

**Lines 126–136 — `POST /emails/{email_id}/feedback`.**
- Accepts `FeedbackIn` (`verdict`).
- Calls `email_service.submit_feedback`.
- Creates/updates the override with the current effective category/priority and appends a `Feedback` row.
- Returns 404 or the effective classification.

---

## 9. `app/api/routes/analytics.py` — 27 lines

**Lines 1–3 — docstring.** Dashboard summary and analytics.

**Lines 5–15 — imports.** FastAPI, SQLAlchemy, auth, DB, `User`, schemas, analytics/email services.

**Line 17 — `router = APIRouter(tags=["analytics"])`.** No prefix, so the paths are `/analytics/summary` and `/analytics`.

**Lines 17–21 — `GET /analytics/summary`.**
- Requires auth.
- Loads all owned emails via `email_service.load_user_emails`.
- Calls `analytics_service.summarize`.
- Returns counts, not-applicable, needs-review, academic, job/career, total, unread, category counts, and the next six deadlines.

**Lines 23–27 — `GET /analytics`.**
- Loads all owned emails.
- Counts “incorrect” corrections via `count_corrections`.
- Calls `analytics_service.compute`.
- Returns priority/category distributions, volume by day, needs-review, corrections, correction rate, and total.

Both endpoints are full scans today; Module 1 recommends SQL aggregation or read models.

---

## 10. `app/api/routes/preferences.py` — 69 lines

**Lines 1–3 — docstring.** User preference routes.

**Lines 5–17 — imports.** FastAPI, SQLAlchemy, auth, DB, `ConsentRecord`, `User`, preference schemas, auth service, serializers, `ensure_preferences`.

**Line 19 — `_CONSENT_VERSION = "1.0"`.** The consent version recorded for AI processing. It is duplicated from settings (`settings.ai_consent_version`) and should be unified later.

**Lines 20–29 — `_preferences_out(prefs)`.**
- Serializes the ORM preferences to camelCase: `defaultView`, `theme`, `reviewThreshold`, `aiConsent`, `notifications`, `syncIntervalMinutes`.
- This is separate from the Pydantic response model, which also enforces the shape.

**Lines 31–35 — `GET /preferences`.**
- `ensure_preferences` creates a default row if missing.
- Commits because the row may be new.
- Returns the serialized preferences.

**Lines 38–68 — `PATCH /preferences`.**
- `payload.model_dump(exclude_unset=True)` means only fields the client sent are considered.
- Lines 46–48 update `default_view` and `theme` as free-form strings. This is a known validation gap.
- Line 49 updates `review_threshold`.
- Line 50 updates `sync_interval_minutes` (validated 1–1440 by the schema, but unused by any scheduler today).
- Lines 51–52 replace the entire `notifications` object when provided. This is not a deep merge; omitted notification keys are reset to the schema defaults. Module 1 recommends a merge or per-field patch.
- Lines 53–63 handle `ai_consent`: set the boolean and append a `ConsentRecord` with `consent_type="ai_processing"`, the version, and the granted flag. This is an append-only consent history.
- Line 64 records an audit event with the names of changed fields (not values).
- Lines 65–67 commit, refresh, and return the updated preferences.

---

## 11. `app/api/routes/data.py` — 59 lines

**Lines 1–3 — docstring.** Export and delete (privacy rights).

**Lines 5–18 — imports.** `json`, datetime/timezone, FastAPI, SQLAlchemy `delete`, DB, `EmailAccount`, `User`, services.

**Lines 21–44 — `GET /data/export`.**
- Ensures preferences exist (may create).
- Loads accounts and every email regardless of account status (`all_user_emails_any_status`) so disconnected accounts are included.
- Builds a payload with `exportedAt`, `user`, `preferences`, `accounts`, and `emails`. Emails use the effective override.
- `json.dumps(..., indent=2, default=str)` serializes datetimes and any non-JSON values.
- Records `data.export`, commits, returns an `application/json` response.
- The whole payload is built in memory; large accounts need streaming or an async export job.

**Lines 46–59 — `DELETE /data`.**
- Deletes all `EmailAccount` rows for the user. Cascades delete `email_messages`, `classifications`, overrides, feedback, and sync events.
- Resets preferences to defaults: priority view, light theme, 0.55 threshold, AI consent false, default notifications, 30-minute sync.
- Records `data.delete`, commits, returns 204.
- It does **not** delete the user, sessions, consent records, or audit events. That is a deliberate retention choice, but it means this is not a full privacy erase.

---

## 12. `app/api/routes/ai.py` — 51 lines

**Lines 1–3 — docstring.** AI status and single-email analysis.

**Lines 5–19 — imports.** FastAPI, SQLAlchemy, dependencies, DB, `User`, AI schemas, and AI service functions/errors.

**Line 21 — `router = APIRouter(tags=["ai"])`.** No prefix; paths are `/ai/status` and `/emails/{id}/ai/analyze`.

**Lines 22–27 — `GET /ai/status`.**
- Requires auth.
- Returns `ai_status(db, current)`: enabled flag, provider name (only when enabled), consent requirement/version, current consent, strict-schema flag, metadata-only flag, and rules-authoritative flag.

**Lines 30–50 — `POST /emails/{email_id}/ai/analyze`.**
- Rate limited 10 per minute per authenticated user.
- Calls `analyze_email_with_ai`.
- `ConsentRequiredError` -> 403.
- `AIUnavailableError` -> 409.
- `None` -> 404 (not owned/visible).
- Returns the advisory analysis: provider, provenance, `applied=false`, consensus, needs-review, rules result, AI result, recommended result, generated time.
- Nothing is written to the mailbox or stored classification; only an audit event is added.

---

## 13. `app/core/config.py` — 204 lines

**Lines 1–3 — docstring.** Environment-driven configuration.

**Lines 5–12 — imports.** `ipaddress`, `lru_cache`, Pydantic validators, `BaseSettings`, settings config.

**Lines 14–16 — `KNOWN_ENVIRONMENTS`.** The four accepted names. The comment explains the fail-closed rule: anything else is treated as production-like.

**Lines 17–85 — `class Settings(BaseSettings)`.**
- `model_config`: reads `.env`, UTF-8, case-insensitive, ignores unknown keys.
- `app_name`, `api_v1_prefix`, `environment`.
- `database_url` defaults to SQLite.
- `secret_key` defaults to a clearly insecure development value; production validation rejects it.
- `jwt_algorithm` defaults to HS256.
- `access_token_expire_minutes` defaults to 720 (12 hours). The comment explains that server-side sessions allow revocation before expiry.
- `password_reset_token_ttl_minutes` defaults to 30.
- `rate_limit_enabled` defaults to true; the comment documents per-process behavior.
- `trusted_proxies` is a comma-separated list of trusted proxy IPs/CIDRs; empty means no forwarded-header trust.
- `cors_origins` defaults to the Vite dev origin.
- `demo_mode` defaults to true.
- Google credentials and `google_redirect_uri` default to empty/localhost. The comment explains that the redirect lands on the web app, which forwards the code to the backend.
- `gmail_readonly_scope` is the narrow read-only scope.
- `gmail_sync_page_size=50`, `gmail_sync_cap=500`; the comment explains the bounded sync and honest partial result.
- `token_encryption_key` and `token_encryption_keys` support the active/retired Fernet key ring.
- `ai_enabled=false`, `ai_provider="mock"`, `ai_consent_version="1.0"`.

**Lines 87–96 — `_normalize_environment`.**
- A `before` validator: trims and lowercases strings. This makes `Production`, `PRODUCTION`, and ` production ` all reach the same safety checks.
- Non-strings pass through unchanged (Pydantic will then reject them).

**Lines 99–111 — `_validate_trusted_proxies`.**
- Splits on commas, skips empty entries, and parses each with `ipaddress.ip_network(..., strict=False)`.
- Invalid entries raise a `ValueError` with a clear message. This prevents silently ignoring a typo that would weaken IP trust.

**Lines 116–118 — `cors_origin_list`.** Splits `cors_origins`, trims, drops empties.

**Lines 121–122 — `google_configured`.** True only when both client id and secret are non-empty.

**Lines 125–126 — `token_encryption_key_list`.** Splits retired keys, trims, drops empties.

**Lines 129–142 — environment predicates.** `is_development`, `is_test`, `is_staging`, `is_production` compare the normalized string.

**Lines 145–147 — `is_debug`.** True for development/test. Used for zero-config demo defaults and dev-only routes.

**Lines 150–157 — `production_like`.** `not is_debug`. The docstring explains the fail-closed behavior for staging and unknown values.

**Lines 160–170 — `trusted_proxy_networks`.** Parses the same entries into network objects for `client_ip.py`. This duplicates parsing but returns typed objects.

**Lines 172–197 — `_production_safety` (model validator, after).**
- Returns immediately for development/test.
- Otherwise accumulates problems:
  - `DEMO_MODE` must be false.
  - `SECRET_KEY` must be non-empty, not start with `dev-`, and at least 32 characters.
  - `TOKEN_ENCRYPTION_KEY` must be set.
  - Google client id/secret must be configured.
  - Rate limiting must be enabled.
  - `DATABASE_URL` must not be the default SQLite path.
- Raises one `ValueError` listing all problems. This is why a production-like environment cannot boot with development defaults.

**Lines 199–201 — `get_settings`.** `@lru_cache` constructs `Settings` once per process.

**Line 204 — `settings = get_settings()`.** The module-level singleton imported everywhere. Tests can override it before import or use environment variables.

---

## 14. `app/core/constants.py` — 43 lines

**Lines 1–3 — docstring.** Single source of truth for categories/priorities; mirrors the web types.

**Lines 7–19 — `CATEGORIES`.** Eleven categories in display order: Personal, Work, Academic, Job/Career, Finance/Billing, Promotions, Newsletters, Notifications, Spam, Suspected Phishing, Other.

**Line 21 — `PRIORITIES`.** `RED`, `YELLOW`, `GREEN`.

**Lines 25–30 — `BULK_CATEGORIES`.** Promotions, Newsletters, Spam, Suspected Phishing. Their priority is always `None` (not applicable), never GREEN.

**Line 32 — `CLASSIFIER_VERSION = "rules-1.0.0"`.** Stored on every classification for reproducibility.

**Line 33 — `REVIEW_THRESHOLD = 0.55`.** Below this confidence, `needs_review` becomes true.

**Lines 35–36 — `is_bulk_category`.** Membership test.

**Lines 39–43 — `normalize_priority`.** Forces `None` for bulk categories; otherwise returns the given priority. This is the guard that keeps the analytics invariant.

---

## 15. `app/core/security.py` — 62 lines

**Lines 1–5 — docstring.** Argon2id passwords, HS256 JWT, bearer tokens, no cookie auth so CSRF is not applicable.

**Lines 7–17 — imports.** datetime, typing, `jwt`, Argon2 `PasswordHasher` and exceptions, settings.

**Line 19 — `_hasher = PasswordHasher()`.** Default Argon2 parameters. One instance is reused; the library is thread-safe for hash/verify.

**Lines 23–24 — `hash_password`.** Returns the encoded Argon2 hash string.

**Lines 27–33 — `verify_password`.**
- Returns false for a missing hash (OAuth/demo users).
- Calls `_hasher.verify(hash, password)`.
- Catches mismatch, verification error, and invalid hash and returns false. This avoids leaking which failure occurred.

**Lines 36–55 — `create_access_token(subject, session_id, expires_minutes=None)`.**
- Uses the configured expiry unless overridden.
- Builds `sub`, `jti`, `iat`, `exp` (integer Unix timestamps).
- Encodes with the configured secret and algorithm.
- The docstring explains that the session id must reference an active row; `get_current_user` enforces it.

**Lines 58–62 — `decode_access_token`.**
- Calls `jwt.decode` with the secret and allowed algorithm.
- Returns the payload or `None` on any PyJWT error (expired, bad signature, malformed).
- It does not check `iss`/`aud`; Module 1 recommends adding them for new token types.

---

## 16. `app/core/time.py` — 37 lines

**Lines 1–16 — docstring.** Explains the SQLite-naive vs PostgreSQL-aware datetime problem and the single normalization boundary.

**Lines 18–19 — imports.** datetime/timezone.

**Lines 21–23 — `utcnow`.** Returns `datetime.now(timezone.utc)`, always aware.

**Lines 26–37 — `as_utc`.**
- `None` passes through.
- Naive values are assumed UTC and tagged with UTC.
- Aware values are converted to UTC.
- Used before comparing database datetimes (sessions, password reset expiry).

---

## 17. `app/core/password_policy.py` — 43 lines

**Lines 1–5 — docstring.** Shared policy for registration and reset.

**Lines 7–9 — imports.** `re`.

**Lines 11–12 — length constants.** Minimum 10, maximum 200.

**Lines 14–17 — regexes.** Lowercase, uppercase, digit, symbol (anything not alphanumeric).

**Lines 21–35 — `password_problems`.**
- Checks length and appends a message.
- Counts how many of the four classes match.
- Requires at least three classes.
- Returns a list of human-readable problems (empty means valid).

**Lines 38–43 — `validate_password`.**
- Calls `password_problems`.
- Raises `ValueError` with the joined messages, or returns the password.
- Used by Pydantic validators and by password reset.

---

## 18. `app/core/ratelimit.py` — 65 lines

**Lines 1–26 — docstring.** Documents the fixed-window design and its limitations: per-process, IP/user keyed, memory bounded by pruning, proxy-header caveats.

**Lines 28–31 — `FixedWindowRateLimiter.__init__`.**
- `_buckets` maps a key to a deque of attempt timestamps.
- `_lock` is a `threading.Lock` protecting the dict/deques. FastAPI sync endpoints run in a thread pool, so this matters.

**Lines 33–58 — `allow(key, limit, window_seconds)`.**
- `now = time.monotonic()` avoids wall-clock jumps.
- `cutoff = now - window_seconds`.
- Under the lock: get/create the bucket.
- Lines 48–49 prune timestamps at or before the cutoff.
- Lines 50–52 if the bucket is full, compute `retry_after` from the oldest timestamp (at least 1 second) and return `(False, retry_after)`.
- Lines 53–54 otherwise append the attempt and return `(True, 0)`.

**Lines 60–62 — `clear`.** Empties all buckets under the lock. Used by tests.

**Line 65 — `limiter = FixedWindowRateLimiter()`.** Process-wide singleton used by `deps.rate_limited`.

---

## 19. `app/core/client_ip.py` — 72 lines

**Lines 1–22 — docstring.** The trust policy: use the socket peer by default; trust `X-Forwarded-For` only when the peer is a configured proxy; walk right-to-left; malformed chains fall back to the peer.

**Lines 24–31 — imports and type aliases.** `ipaddress`, `Request`, network/address unions, `UNKNOWN_CLIENT`.

**Lines 34–38 — `_parse_address`.** Strips and parses an IP; returns `None` on failure.

**Lines 41–42 — `_is_trusted`.** Membership test against configured networks.

**Lines 45–49 — `_forwarded_values`.** Reads `x-forwarded-for`, splits on commas, trims, drops empties.

**Lines 52–72 — `resolve_client_ip(request, trusted_networks)`.**
- Gets the direct peer from `request.client.host`; returns `"unknown"` if absent.
- Parses the peer. If unparseable or not trusted, returns the peer string. This ignores forwarded headers entirely for untrusted peers.
- If trusted, iterates forwarded values from right to left. The rightmost untrusted address is the closest attributable hop.
- A malformed candidate returns the peer (fail-safe).
- If every candidate is trusted, returns the peer.
- The result is used as the rate-limit bucket key.

---

## 20. `app/core/logging.py` — 18 lines

**Lines 1–5 — docstring.** “Never log secrets or email bodies.”

**Lines 7–8 — imports/flag.** `logging`, `_CONFIGURED`.

**Lines 10–18 — `configure_logging(level=INFO)`.**
- Returns immediately if already configured.
- Calls `logging.basicConfig` with a timestamp/level/logger format.
- Sets the flag.
- There is no structured JSON logging, request id, or log level from settings yet.

---

## 21. `app/db/base.py` — 9 lines

**Lines 1–5 — docstring/import.** `DeclarativeBase`.

**Lines 8–9 — `class Base(DeclarativeBase)`.** The single declarative base for all ORM models. Alembic and `create_all` read `Base.metadata`. Module 1 recommends adding a naming convention here.

---

## 22. `app/db/session.py` — 55 lines

**Lines 1–5 — docstring.** SQLite default, PostgreSQL target.

**Lines 7–16 — imports.** Generator, SQLAlchemy engine/session, settings.

**Line 18 — `_is_sqlite`.** Detects the URL prefix.

**Lines 20–25 — `engine = create_engine(...)`.**
- `connect_args={"check_same_thread": False}` only for SQLite (FastAPI thread pool).
- `pool_pre_ping=True` checks stale connections before use.
- `future=True` selects 2.0 behavior.
- No explicit pool sizing/timeouts; add for PostgreSQL.

**Line 27 — `SessionLocal`.** `sessionmaker` with `autoflush=False`, `autocommit=False`, `future=True`. Callers commit explicitly.

**Lines 30–35 — SQLite foreign-key hook.** On each SQLite connection, executes `PRAGMA foreign_keys=ON` so cascades and FK constraints work. PostgreSQL does not need this.

**Lines 38–43 — `get_db`.**
- Creates a session.
- Yields it to the route.
- Always closes it in `finally`. It does **not** commit or roll back; services own transactions. An uncommitted change is discarded on close.

**Lines 46–55 — `init_db`.**
- Imports `app.models` so all tables register on `Base.metadata`.
- Imports `Base`.
- Calls `create_all(bind=engine)`.
- Used only in development/test via `main.lifespan`; production uses Alembic.

---

## 23. `app/models/user.py` — 49 lines

**Lines 1–3 — docstring.** User account model.

**Lines 5–12 — imports.** `uuid`, datetime/timezone, SQLAlchemy `DateTime`, `String`, ORM mapping, `Base`.

**Lines 14–15 — `_uuid`.** Returns a random UUID4 string. Used as the default primary key.

**Lines 18–19 — `utcnow`.** Aware UTC now, used as the column default.

**Lines 22–23 — `class User(Base)` / `__tablename__ = "users"`.**

**Lines 25–27 — `id`.** `String(36)` primary key, default `_uuid`.

**Line 28 — `display_name`.** `String(120)`, not null.

**Line 29 — `email`.** `String(320)`, not null, unique, indexed. Registration lowercases before storing.

**Line 30 — `password_hash`.** `String(255)`, nullable. Null for OAuth/demo users.

**Line 31 — `auth_provider`.** `String(20)`, default `"password"`.

**Line 32 — `google_sub`.** `String(64)`, nullable, unique. Currently unused by the OAuth flow (identity comes from the Gmail profile). Either populate it later or remove it from the active path.

**Line 33 — `status`.** `String(20)`, default `"active"`. `get_current_user` requires `"active"`.

**Line 34 — `is_demo`.** Boolean, default false. Serialized to the client.

**Lines 35–39 — password reset fields.** `password_reset_nonce_hash` (`String(64)`) and `password_reset_nonce_expires_at` (`DateTime(timezone=True)`), both nullable. Only the SHA-256 hash of the nonce is stored.

**Lines 40–41 — timestamps.** `created_at` and `updated_at`, timezone-aware, with `utcnow` defaults and `onupdate` for updates.

**Lines 43–49 — relationships.**
- `accounts`: one-to-many `EmailAccount`, cascade delete.
- `preferences`: one-to-one `UserPreferences`, cascade delete.
- `sessions`: one-to-many `UserSession`, cascade delete.
- The string forward references avoid circular imports; `models/__init__` imports everything.

---

## 24. `app/models/mail.py` — 132 lines

**Lines 1–3 — docstring.** Mailbox models; full bodies are never persisted.

**Lines 5–23 — imports.** `uuid`, datetime, SQLAlchemy types (`JSON`, `Boolean`, `DateTime`, `Float`, `ForeignKey`, `Integer`, `String`, `Text`, `UniqueConstraint`), ORM mapping, `Base`, `utcnow`.

**Lines 26–27 — `_uuid`.** Same UUID4 string helper.

**Lines 30–31 — `EmailAccount` / `__tablename__ = "email_accounts"`.**

**Lines 32–34 — `__table_args__`.** Unique `(user_id, provider, provider_account_id)` named `uq_account_identity`. This prevents duplicate connections to the same mailbox for a user.

**Lines 36–37 — `id`, `user_id`.** UUID PK; FK to `users.id` with `ondelete="CASCADE"`, indexed.

**Line 38 — `provider`.** `String(20)`, default `"gmail"`.

**Line 39 — `provider_account_id`.** `String(320)`, the mailbox address.

**Line 40 — `status`.** `String(20)`, default `"connected"`. Disconnect sets `"disconnected"`.

**Line 41 — `granted_scopes`.** JSON list, default empty. Stores the scopes returned/granted.

**Line 42 — `encrypted_refresh_token`.** `Text`, nullable. Fernet ciphertext; demo never stores a real token.

**Line 43 — `last_synced_at`.** Nullable aware datetime.

**Lines 44–45 — `created_at`, `updated_at`.** Defaults/onupdate.

**Lines 47–55 — relationships.**
- `user` back-populates `User.accounts`.
- `emails`: one-to-many, cascade delete.
- `sync_events`: one-to-many, cascade delete.

**Lines 57–58 — `EmailMessage` / `__tablename__ = "email_messages"`.**

**Lines 59–61 — `__table_args__`.** Unique `(account_id, provider_message_id)` named `uq_message_identity`. This is the core idempotency guarantee.

**Lines 63–64 — `id`, `account_id`.** UUID PK; FK to accounts with cascade, indexed.

**Line 65 — `provider_message_id`.** `String(128)`, the Gmail message id.

**Line 66 — `thread_id`.** Nullable `String(128)`.

**Lines 68–69 — sender fields.** `from_name` (`String(200)`, default "") and `from_address` (`String(320)`, default "").

**Line 70 — `to_json`.** JSON list of recipient objects, default empty. Named with `_json` to avoid confusion with Python’s `to`.

**Line 71 — `subject`.** `String(500)`, default "".

**Line 72–73 — `snippet`.** `Text`, default "". Comment: short preview only, never the full body.

**Line 74 — `received_at`.** Aware datetime, not null, indexed. Used for sorting and analytics.

**Line 75 — `is_unread`.** Boolean, default false.

**Line 76 — `has_attachments`.** Boolean, default false. Only a flag; no attachment content.

**Line 77 — `created_at`.** Default now.

**Lines 79–89 — relationships.**
- `account` back-populates `EmailAccount.emails`.
- `classification`: one-to-one, cascade delete.
- `override`: one-to-one, cascade delete.
- `feedback`: one-to-many, cascade delete.

**Lines 91–92 — `Classification` / `__tablename__ = "classifications"`.**

**Lines 94–96 — `id`, `email_id`.** UUID PK; FK unique + indexed. One classification per email.

**Line 97 — `category`.** `String(40)`, not null.

**Line 99 — `priority`.** `String(10)`, nullable. Comment: NULL means not applicable for bulk categories, never GREEN.

**Line 100 — `confidence`.** Float, default 0.0.

**Line 101 — `explanation`.** `Text`, default "".

**Line 102 — `suggested_action`.** `String(300)`, default "".

**Line 103 — `detected_deadline`.** `String(10)`, nullable. An ISO date string. Module 1 recommends a first-class deadline table.

**Line 104 — `needs_review`.** Boolean, default false.

**Line 105 — `classifier_version`.** `String(40)`, default `"rules-1.0.0"`.

**Lines 106–107 — `classified_at`, `updated_at`.** Defaults/onupdate.

**Line 109 — `email`.** Back-populates `EmailMessage.classification`.

**Lines 113–132 — `ClassificationOverride`.**
- Docstring explains: the computed `Classification` is never mutated; effective values come from the override when present; deleting the override restores the computed result.
- `id` UUID PK.
- `email_id` FK unique + indexed (one override per email).
- `category` `String(40)`.
- `priority` `String(10)` nullable.
- `verdict` `String(20)` nullable (`correct`/`incorrect`).
- `updated_at` aware datetime with onupdate.
- `email` back-populates `EmailMessage.override`.

---

## 25. `app/models/engagement.py` — 104 lines

**Lines 1–3 — docstring.** Feedback, preferences, consent, audit, sessions, sync events.

**Lines 5–13 — imports.** `uuid`, datetime, SQLAlchemy types, ORM, `Base`, `utcnow`.

**Lines 16–17 — `_uuid`.** UUID4 string helper.

**Lines 20–21 — `Feedback` / `__tablename__ = "feedback"`.**

**Lines 23–27 — columns.** `id`; `email_id` FK cascade indexed; `user_id` FK cascade indexed; `verdict` `String(20)` (`correct`/`incorrect`); `created_at`.

**Line 29 — `email`.** Back-populates `EmailMessage.feedback`.

**Lines 32–33 — `UserPreferences` / `__tablename__ = "user_preferences"`.**

**Lines 35–38 — `id`, `user_id`.** UUID PK; FK unique + indexed (one row per user).

**Line 39 — `default_view`.** `String(20)`, default `"priority"`.

**Line 40 — `theme`.** `String(20)`, default `"light"`.

**Line 41 — `review_threshold`.** Float, default 0.55.

**Line 42 — `ai_consent`.** Boolean, default false. This is the current-state boolean; `ConsentRecord` is the history.

**Lines 43–45 — `notifications`.** JSON, default `{"emailDigest": True, "highPriorityPush": True, "reviewReminders": True}`. No delivery exists yet.

**Line 46 — `sync_interval_minutes`.** Integer, default 30. Stored but unused by any scheduler.

**Line 47 — `updated_at`.** Default/onupdate.

**Line 49 — `user`.** Back-populates `User.preferences`.

**Lines 52–53 — `ConsentRecord` / `__tablename__ = "consent_records"`.**

**Lines 55–60 — columns.** `id`; `user_id` FK cascade indexed; `consent_type` `String(40)` (e.g. `ai_processing`); `version` `String(20)`; `granted` Boolean; `created_at`.

This is append-only: each grant/revoke is a new row. Module 1 recommends adding `scope`, `revoked_at`, `ip_hash`, and `evidence`.

**Lines 63–64 — `AuditEvent` / `__tablename__ = "audit_events"`.**

**Lines 66–71 — columns.** `id`; `user_id` FK `SET NULL` nullable (preserves events if a user is deleted); `action` `String(60)`; `target` `String(120)` nullable; `meta` JSON default dict; `created_at` indexed.

No index on `user_id` today; Module 1 recommends `(user_id, created_at)`.

**Lines 74–75 — `UserSession` / `__tablename__ = "user_sessions"`.**

**Lines 77–91 — columns and relationship.**
- Docstring explains the `jti` binding and immediate revocation.
- `id` `String(36)` PK, no default because the service supplies the UUID.
- `user_id` FK cascade indexed.
- `label` `String(255)`, default "" (user agent).
- `created_at` default now.
- `expires_at` not null.
- `revoked_at` nullable.
- `user` relationship (no back-populate needed).

**Lines 94–95 — `SyncEvent` / `__tablename__ = "sync_events"`.**

**Lines 97–104 — columns and relationship.**
- `id` UUID PK.
- `account_id` FK cascade indexed.
- `status` `String(20)`, default `"success"`.
- `message` `Text`, default "".
- `added` Integer, default 0.
- `created_at` indexed.
- `account` back-populates `EmailAccount.sync_events`.

Module 1 recommends adding start/finish times, cursor before/after, error code, attempt, and job id.

---

## 26. `app/models/__init__.py` — 30 lines

**Lines 1–3 — docstring.** Importing this package registers all tables on `Base.metadata` so Alembic and `create_all` see them.

**Lines 5–14 — imports.** `Base`; engagement models; mail models; user models and `utcnow`.

**Lines 16–29 — `__all__`.** Explicitly exports every model and `utcnow`. This is the import surface used by routes/services and by Alembic.

---

## 27. `app/schemas/common.py` — 31 lines

**Lines 1–3 — docstring.** camelCase JSON for web/mobile clients.

**Lines 5–8 — imports.** `Generic`, `TypeVar`, `BaseModel`, `ConfigDict`.

**Lines 10–12 — `to_camel`.** Splits on underscores, keeps the first part, capitalizes the rest. `display_name` -> `displayName`.

**Lines 15–20 — `CamelModel`.**
- `alias_generator=to_camel` emits camelCase.
- `populate_by_name=True` accepts either snake_case or camelCase on input.
- `from_attributes=True` allows constructing from ORM objects.
- All response/request schemas inherit this.

**Line 22 — `T = TypeVar("T")`.** Generic item type for pagination.

**Lines 26–31 — `Paginated(CamelModel, Generic[T])`.** Fields: `items`, `total`, `page`, `page_size`, `total_pages`. Serialized as `items`, `total`, `page`, `pageSize`, `totalPages`.

---

## 28. `app/schemas/auth.py` — 60 lines

**Lines 1–3 — docstring.** Authentication schemas.

**Lines 5–8 — imports.** `EmailStr`, `Field`, `field_validator`; password policy constants and validator; `CamelModel`.

**Lines 11–24 — `RegisterIn`.**
- `display_name`: 1–120 characters.
- `email`: `EmailStr` (validated syntax).
- `password`: 10–200 characters, with a description.
- `_password_meets_policy` calls `validate_password`, so the three-class rule is enforced at the schema boundary.

**Lines 26–28 — `LoginIn`.**
- `email`: `EmailStr`.
- `password`: 1–200 characters. Login intentionally does not re-check the full policy; it only verifies against the stored hash. This avoids rejecting legacy passwords and reveals less.

**Lines 31–32 — `PasswordResetIn`.** Only `email: EmailStr`.

**Lines 35–47 — `PasswordResetConfirmIn`.**
- `token`: 16–256 characters.
- `password`: same policy as registration.
- The validator enforces the character-class rule.

**Lines 49–54 — `UserOut`.** `id`, `display_name`, `email`, `auth_provider`, `is_demo`. Serialized to camelCase.

**Lines 57–60 — `TokenOut`.** `access_token`, `token_type` default `"bearer"`, `user: UserOut`. Serialized as `accessToken`, `tokenType`, `user`.

---

## 29. `app/schemas/email.py` — 71 lines

**Lines 1–3 — docstring.** Email and classification schemas.

**Lines 5–10 — imports.** datetime, `Literal`, `Field`, constants, `CamelModel`.

**Lines 12–13 — type aliases.** `Priority = Literal["RED","YELLOW","GREEN"]`; `Verdict = Literal["correct","incorrect"]`. These constrain input at the schema boundary.

**Lines 17–19 — `EmailAddressOut`.** `name`, `address`.

**Lines 22–33 — `ClassificationOut`.**
- `priority: Priority | None` — null for bulk categories.
- `category: str` (not a Literal; category validation happens in the service).
- `confidence: float`.
- `explanation`, `suggested_action`.
- `detected_deadline: str | None`.
- `needs_review: bool`.
- `classifier_version`, `classified_at`.
- `is_manual_override: bool = False`.
- `feedback_verdict: Verdict | None = None`.

**Lines 36–48 — `EmailListItemOut`.**
- `id`, `account_id`, `provider_message_id`, `thread_id`.
- `from_: EmailAddressOut = Field(alias="from")` — the trailing underscore avoids the Python keyword; the alias emits `from`.
- `to: list[EmailAddressOut]`.
- `subject`, `snippet`, `received_at`, `is_unread`, `has_attachments`.
- `classification: ClassificationOut`.

**Lines 51–53 — `EmailOut`.** Extends the list item with `body: str = ""`. The comment states bodies are never persisted server-side.

**Lines 56–59 — `ClassificationPatchIn`.** `category: str | None`, `priority: Priority | None`, `verdict: Verdict | None`. All optional; `model_fields_set` distinguishes omitted from explicit null.

**Lines 62–63 — `FeedbackIn`.** `verdict: Verdict` required.

**Lines 66–71 — validators.** `validate_category` checks membership in `CATEGORIES`; `validate_priority` allows `None` or membership in `PRIORITIES`. They are helper functions, not Pydantic validators; the service calls the category/priority checks explicitly.

---

## 30. `app/schemas/account.py` — 40 lines

**Lines 1–3 — docstring.** Mailbox account schemas.

**Lines 5–7 — imports.** datetime, `CamelModel`.

**Lines 10–17 — `AccountOut`.** `id`, `provider`, `address`, `status`, `granted_scopes`, `last_synced_at`, `created_at`. Serialized to camelCase.

**Lines 20–23 — `SyncResultOut`.** `added`, `status`, `message`.

**Lines 26–31 — `SyncEventOut`.** `account_id`, `at`, `status`, `message`, `added`.

**Lines 34–35 — `OAuthStartOut`.** `authorization_url`.

**Lines 38–40 — `OAuthCompleteIn`.** `code`, `state`. Both required strings.

---

## 31. `app/schemas/analytics.py` — 53 lines

**Lines 1–3 — docstring.** Analytics and dashboard schemas.

**Lines 5–6 — import.** `CamelModel`.

**Lines 8–15 — `UpcomingDeadlineOut`.** `email_id`, `subject`, `from_` (serialized as `from` via camel alias? Actually `from_` -> `from` because `to_camel("from_")` splits to `["from", ""]` and yields `"from"`), `deadline`, `confidence`, `category`, `priority`. Wait: `to_camel("from_")` -> first `"from"`, rest `[""]` -> `"from" + ""` = `"from"`. Correct.
- `deadline` is a string date.

**Lines 18–28 — `DashboardSummaryOut`.** `counts` (dict of RED/YELLOW/GREEN), `not_applicable`, `needs_review`, `academic`, `job_career`, `total`, `unread`, `category_counts`, `upcoming_deadlines`.

**Lines 31–33 — `PriorityDistributionItem`.** `priority`, `count`.

**Lines 36–38 — `CategoryDistributionItem`.** `category`, `count`.

**Lines 41–43 — `VolumeByDayItem`.** `date`, `count`.

**Lines 46–53 — `AnalyticsOut`.** `priority_distribution`, `category_distribution`, `volume_by_day`, `needs_review`, `corrections`, `correction_rate`, `total`.

---

## 32. `app/schemas/preferences.py` — 31 lines

**Lines 1–3 — docstring.** Preference schemas.

**Lines 5–7 — imports.** `Field`, `CamelModel`.

**Lines 10–13 — `Notifications`.** `email_digest`, `high_priority_push`, `review_reminders`, all default true. Serialized to camelCase.

**Lines 16–22 — `PreferencesOut`.** `default_view`, `theme`, `review_threshold`, `ai_consent`, `notifications`, `sync_interval_minutes`.

**Lines 25–31 — `PreferencesPatch`.**
- `default_view`, `theme`: optional free-form strings (validation gap).
- `review_threshold`: optional, 0.0–1.0.
- `ai_consent`: optional bool.
- `notifications`: optional `Notifications`.
- `sync_interval_minutes`: optional, 1–1440.

---

## 33. `app/schemas/ai.py` — 39 lines

**Lines 1–3 — docstring.** AI route schemas.

**Lines 5–6 — import.** `CamelModel`.

**Lines 8–16 — `AIStatusOut`.** `enabled`, `provider` (nullable), `consent_required`, `consent_version`, `consented`, `strict_schema_validation`, `metadata_only`, `rules_authoritative`.

**Lines 19–26 — `AIResultOut`.** `category`, `priority` (nullable), `confidence`, `explanation`, `suggested_action`, `detected_deadline`, `needs_review`.

**Lines 29–39 — `AIAnalysisOut`.** `email_id`, `provider`, `provenance`, `applied`, `consensus`, `needs_review`, `rules_result`, `ai_result`, `recommended`, `generated_at`.

---

## What this part establishes

- The HTTP layer is thin and consistent: auth dependency, ownership checks, explicit status codes, one error envelope.
- The service layer owns transactions and business rules; routes do not contain domain logic.
- The models encode the privacy invariant (no body column) and idempotency (unique constraints).
- The schemas define the camelCase contract and the validation boundaries.
- The core utilities are deliberately small and testable.

Part 2 covers the services (where the actual behavior lives), migrations, configuration files, and the test suite.
