# API reference (`/api/v1`)

Base URL (dev): `http://localhost:8000/api/v1` · Interactive docs: `/docs`.

All responses are JSON in **camelCase**. Authenticated endpoints expect
`Authorization: Bearer <token>`. Errors use `{ "error": "...", "detail": ... }`.

Validation failures return `422` with `detail` as a list of
`{ "type", "loc", "msg" }` entries. Raw submitted values and internal context are
**never** echoed back — passwords, emails, and OAuth codes do not appear in error
responses.

Priorities are `RED | YELLOW | GREEN`; **bulk categories** (Promotions,
Newsletters, Spam, Suspected Phishing) always have `priority: null`
("not applicable"), never `GREEN`.

## Health

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/health` | no | Liveness: `{ status, service, environment }` |

## Auth

Tokens are JWTs bound to a server-side session (`jti`). Logout revokes the
current session; password change revokes all of them; tokens issued before this
hardening (no `jti`) are rejected and clients re-login.

`password` policy: 10–200 characters with at least three of
lowercase/uppercase/digit/symbol.

| Method | Path | Auth | Body / notes |
| --- | --- | --- | --- |
| POST | `/auth/register` | no | `{ displayName, email, password }` → `{ accessToken, tokenType, user }` (201). 409 if email exists. |
| POST | `/auth/login` | no | `{ email, password }` → token (401 on bad creds) |
| POST | `/auth/demo` | no | Convenience login for the seeded demo user (403 if `DEMO_MODE=false`) |
| POST | `/auth/logout` | yes | 204. Revokes the current server-side session (token stops working immediately) |
| GET | `/auth/me` | yes | Current user |
| GET | `/auth/sessions` | yes | Active device sessions `[{ id, label, createdAt, expiresAt, revokedAt, current }]` |
| DELETE | `/auth/sessions/{sessionId}` | yes | 204. Revoke one device session (including the current one) |
| POST | `/auth/password-reset` | no | `{ email }` → 202 always (no enumeration). Same email revealed already in use? **No** — always accepted. Returns `devResetToken` inline **only** in `development`/`test` for the local flow |
| POST | `/auth/password-reset/confirm` | no | `{ token, password }` → new token + user. 400 on bad/expired token or weak password; revokes all existing sessions |

`user` = `{ id, displayName, email, authProvider, isDemo }`.

## Rate limits

| Endpoint(s) | Limit | Window |
| --- | --- | --- |
| `/auth/register` | 10 | 1 hour |
| `/auth/login`, `/auth/demo` | 20 | 5 minutes |
| `/auth/password-reset`, `/auth/password-reset/confirm` | 5 | 1 hour |
| `/emails/{id}/ai/analyze` | 10 (per user) | 1 minute |
| `/accounts/{accountId}/sync` | 6 (per user) | 1 minute |

A denied request returns `429` `{ "error": "http_error", "detail": "Too many requests..." }`
with a `Retry-After` header (seconds). Limits are enforced **per process** and keyed
by client IP (anonymous) or user id (authenticated); see `app/core/ratelimit.py` for
proxy/multi-worker caveats. Disable for local demos with `RATE_LIMIT_ENABLED=false`.

## Accounts

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/accounts` | yes | List connected mailboxes |
| GET | `/accounts/sync-events` | yes | Recent sync events |
| POST | `/accounts/gmail/connect` | yes | Connect Gmail. In `DEMO_MODE` seeds the fictional mailbox; otherwise raises until OAuth is completed |
| POST | `/accounts/gmail/auth-url` | yes | Start OAuth: `{ authorizationUrl }` from Google (signed `state`; 400 if credentials not configured) |
| POST | `/accounts/gmail/callback` | yes | Complete OAuth: `{ code, state }` → creates/connects the account (400 when `state` is invalid/expired or Google rejects the code) |
| DELETE | `/accounts/{accountId}` | yes | Disconnect. Best-effort revocation of the refresh token at Google; stored credential cleared only on successful revocation |
| POST | `/accounts/{accountId}/sync` | yes | Sync inbox metadata; 404 if unknown, 409 if the token is revoked/expired |

`account` = `{ id, provider, address, status, grantedScopes, lastSyncedAt, createdAt }`.

**OAuth flow (real Gmail).** The browser is redirected to Google's consent screen
(`POST /accounts/gmail/auth-url` → `{ authorizationUrl }`), requesting **only** the
read-only `gmail.readonly` scope. Google redirects to `GOOGLE_REDIRECT_URI` (default
`http://localhost:5173/oauth/gmail/callback`), a web-app page that strips the
one-time `code` from the URL and forwards `code` + signed `state` to
`POST /accounts/gmail/callback`. The exchange and the mailbox identity lookup happen
**server-side**; the code is never logged and never reaches the browser except
implicitly in the Google redirect. The mailbox address is resolved from the Gmail
`users/me/profile` endpoint with the granted access token (no OpenID scopes). OAuth
verification so far is **mock-tested only**; live Google consent has not been
exercised.

**Sync bounds.** `messages.list` is paged at `GMAIL_SYNC_PAGE_SIZE` (default 50) and
a single sync never fetches more than `GMAIL_SYNC_CAP` message ids (default 500).
When the cap is reached before the inbox is exhausted, `POST /accounts/{id}/sync`
returns `status: "partial"` (and records a `partial` sync event) instead of claiming
a complete sync. Provider errors abort the sync and surface as `409` — never as a
false "success". Sync is idempotent: already-seen message ids (including repeats
within one run) are skipped.

## Emails

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/emails` | yes | Paginated list (full bodies never returned) |
| GET | `/emails/{id}` | yes | Detail (`body` is always `""`) |
| GET | `/emails/{id}/classification` | yes | Effective classification |
| PATCH | `/emails/{id}/classification` | yes | Manual correction |
| POST | `/emails/{id}/feedback` | yes | `{ verdict: "correct" \| "incorrect" }` |
| POST | `/emails/{id}/reclassify` | yes | Re-run the rules engine on one message; overrides preserved |
| POST | `/emails/reset-demo` | yes | Clear all manual overrides (204) |
| POST | `/emails/predict-classification` | yes | Advisory ML prediction for raw message content; never writes state |

**`GET /emails` query params:** `search`, `category`, `priority`
(`RED|YELLOW|GREEN|N/A|all`), `reviewOnly`, `unreadOnly`, `sender`, `dateFrom`,
`dateTo`, `sort` (`newest|oldest|priority|confidence`), `page`, `pageSize`,
`categories` (comma-separated for multi-category views).

`PATCH` body: `{ category?, priority?, verdict? }`. Choosing a bulk `category`
forces `priority: null`.

Paginated response: `{ items, total, page, pageSize, totalPages }`.

### Advisory ML classifier

`POST /emails/predict-classification` accepts raw message fields (nothing is
stored):

```json
{
  "from": { "name": "Registrar", "address": "registrar@northfield.edu" },
  "subject": "Assignment 3 submission deadline",
  "snippet": "Due soon",
  "body": "The assignment submission deadline is in 2 days.",
  "receivedAt": "2026-03-01T09:00:00Z",
  "hasAttachments": false
}
```

`receivedAt` defaults to the current UTC time. The response contains
`category`, `priority`, `confidence`, `categoryConfidence`,
`priorityConfidence`, `explanation`, `suggestedAction`, `detectedDeadline`,
`needsReview`, `classifierVersion`, `classifiedAt`, and the comparison against
the rules engine: `ruleCategory`, `rulePriority`, `agreesWithRules`.

`needsReview` is `true` when ML confidence is below the configured
`ML_REVIEW_THRESHOLD` or when the prediction disagrees with the rules result.
The result is **advisory only**: the rules engine remains authoritative, and no
classification, feedback, or mailbox state is written. Bulk categories always
return `priority: null`.

Errors: `401` without a bearer token, `422` for an invalid payload, `503` when
no model has been trained at `ML_MODEL_PATH`, and `500` for an incompatible or
corrupt artifact.

## Analytics

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/analytics/summary` | yes | Dashboard counts + upcoming deadlines |
| GET | `/analytics` | yes | Priority/category distributions, volume by day, correction rate |

## Preferences

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/preferences` | yes | User preferences |
| PATCH | `/preferences` | yes | Partial update; `aiConsent` changes are recorded as consent events |

Preferences = `{ defaultView, theme, reviewThreshold, aiConsent, notifications, syncIntervalMinutes }`.

## AI analysis (Phase 6)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/ai/status` | yes | Adapter status + the user's consent state |
| POST | `/emails/{id}/ai/analyze` | yes | One-off advisory analysis of a single message |

`GET /ai/status` → `{ enabled, provider, consentRequired, consentVersion, consented,
strictSchemaValidation, metadataOnly, rulesAuthoritative }`. Enabled only when
`AI_ENABLED=true`; only the local deterministic `mock` provider exists.

`POST /emails/{id}/ai/analyze`:
- **403** when the owner has not given `aiConsent`,
- **409** when the adapter is disabled (`AI_ENABLED=false`),
- **404** for another user's / unknown email.

Response `{ emailId, provider, provenance, applied, consensus, needsReview,
rulesResult, aiResult, recommended, generatedAt }`. `applied` is always `false`:
AI output is advisory, strictly schema-validated, never written to storage or the
mailbox. On disagreement the **rules result wins** (`recommended` = rules) and
`needsReview` is set to `true`.

## Data control

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/data/export` | yes | Full JSON export (user, preferences, accounts, emails) |
| DELETE | `/data` | yes | Delete all mailbox data + reset preferences (204) |

## Ownership & isolation

Every mail endpoint is scoped to the authenticated user via the account
relationship. Another user's `emailId` returns **404**, never their data.
