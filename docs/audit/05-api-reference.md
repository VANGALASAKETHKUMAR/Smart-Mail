# 05 — API Reference

**Base URL (dev):** `http://localhost:8000/api/v1`
**Interactive docs:** `/docs`
**Content type:** JSON, camelCase field names
**Authentication:** `Authorization: Bearer <accessToken>` on protected routes

## Error envelope

| Source | Status | Body |
| --- | --- | --- |
| Pydantic validation | 422 | `{"error":"validation_error","detail":[{"type","loc","msg"}]}` |
| `HTTPException` | varies | `{"error":"http_error","detail": <string or list>}` |
| Rate limit | 429 | `{"error":"http_error","detail":"Too many requests. Please try again later."}` + `Retry-After` header |

Validation errors intentionally omit submitted values (`input`) and internal context (`ctx`).

## Route summary

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/` (no prefix) | no | Service metadata |
| GET | `/health` | no | Liveness |
| POST | `/auth/register` | no | Create account; returns token |
| POST | `/auth/login` | no | Password login |
| POST | `/auth/demo` | no | Demo-user login (if enabled) |
| POST | `/auth/logout` | yes | Revoke current session |
| GET | `/auth/sessions` | yes | List sessions |
| DELETE | `/auth/sessions/{session_id}` | yes | Revoke one session |
| GET | `/auth/me` | yes | Current user |
| POST | `/auth/password-reset` | no | Request reset |
| POST | `/auth/password-reset/confirm` | no | Complete reset |
| GET | `/accounts` | yes | List mailbox accounts |
| GET | `/accounts/sync-events` | yes | Recent sync events (limit 20) |
| POST | `/accounts/gmail/connect` | yes | Demo connect / guard for real OAuth |
| POST | `/accounts/gmail/auth-url` | yes | Get Google consent URL |
| POST | `/accounts/gmail/callback` | yes | Exchange OAuth code |
| DELETE | `/accounts/{account_id}` | yes | Disconnect account |
| POST | `/accounts/{account_id}/sync` | yes | Sync account |
| GET | `/emails` | yes | List/filter/sort/paginate emails |
| POST | `/emails/reset-demo` | yes | Delete overrides/feedback |
| GET | `/emails/{email_id}` | yes | Email detail |
| GET | `/emails/{email_id}/classification` | yes | Classification only |
| PATCH | `/emails/{email_id}/classification` | yes | Apply manual override |
| POST | `/emails/{email_id}/reclassify` | yes | Re-run rules engine |
| POST | `/emails/{email_id}/feedback` | yes | Submit correct/incorrect |
| GET | `/analytics/summary` | yes | Dashboard summary |
| GET | `/analytics` | yes | Distribution analytics |
| GET | `/preferences` | yes | Get preferences |
| PATCH | `/preferences` | yes | Update preferences |
| GET | `/data/export` | yes | JSON export |
| DELETE | `/data` | yes | Delete mailbox data |
| GET | `/ai/status` | yes | AI availability/consent status |
| POST | `/emails/{email_id}/ai/analyze` | yes | Advisory AI analysis |

## Health

### `GET /health`

Response `200`:

```json
{"status":"ok","service":"SmartMail AI","environment":"development"}
```

## Authentication

### `POST /auth/register`

Body:

```json
{"displayName":"Ada","email":"ada@example.com","password":"Str0ng-Passw0rd"}
```

- Password policy: 10–200 chars, at least 3 of lowercase/uppercase/digit/symbol.
- Response `201`:

```json
{
  "accessToken": "<jwt>",
  "tokenType": "bearer",
  "user": {"id":"...","displayName":"Ada","email":"ada@example.com","authProvider":"password","isDemo":false}
}
```

- `409` if the email already exists.
- Rate limit: 10 per hour per client IP.

### `POST /auth/login`

Body: `{"email":"...","password":"..."}`
- `200` with the same token shape.
- `401 {"error":"http_error","detail":"Invalid credentials"}`.
- Failed attempts are audited as `auth.login_failed`.
- Rate limit: 20 per 5 minutes.

### `POST /auth/demo`

No body.
- `200` token for `demo.student@smartmail.demo`.
- `403 {"detail":"Demo mode disabled"}` when `DEMO_MODE=false`.
- Rate limit: 20 per 5 minutes.

### `POST /auth/logout`

- `204`. Revokes the current session (`jti`); the JWT stops working immediately.

### `GET /auth/sessions`

Response: list of

```json
{"id":"...","label":"User-Agent…","createdAt":"...","expiresAt":"...","revokedAt":null,"current":true}
```

### `DELETE /auth/sessions/{session_id}`

- `204`; `404` if not owned/not found. Can revoke the current session.

### `GET /auth/me`

Response: `{"id","displayName","email","authProvider","isDemo"}`.

### `POST /auth/password-reset`

Body: `{"email":"..."}`
- Always `202 {"status":"accepted"}` (no account enumeration).
- In development/test only, may include `devResetToken`.
- Rate limit: 5 per hour.

### `POST /auth/password-reset/confirm`

Body: `{"token":"...","password":"..."}`
- `200` token + user on success.
- `400` for invalid/expired token or weak password.
- Revokes all existing sessions.
- Rate limit: 5 per hour.

## Accounts

### `GET /accounts`

Response: list of

```json
{
  "id":"...","provider":"gmail","address":"...","status":"connected",
  "grantedScopes":["https://www.googleapis.com/auth/gmail.readonly"],
  "lastSyncedAt":"...","createdAt":"..."
}
```

### `GET /accounts/sync-events`

Response: up to 20 events, newest first:

```json
{"accountId":"...","at":"...","status":"success|partial|error","message":"...","added":3}
```

### `POST /accounts/gmail/connect`

- Demo mode: creates/reconnects the fictional demo account and seeds emails.
- Non-demo with Google configured: `400 "Real Gmail accounts must connect through the OAuth flow"`.
- Non-demo without Google: `400 "Gmail is not configured; set GOOGLE_CLIENT_ID/SECRET"`.
- Response: `AccountOut`.

### `POST /accounts/gmail/auth-url`

- Response: `{"authorizationUrl":"https://accounts.google.com/o/oauth2/v2/auth?..."}`
- `400` if Google is not configured.
- State is a signed JWT valid for 10 minutes.

### `POST /accounts/gmail/callback`

Body: `{"code":"...","state":"..."}`
- Verifies state subject matches the current user, exchanges the code, resolves the mailbox address, upserts the account, stores the encrypted refresh token.
- `400` on invalid/expired state or OAuth failure.
- Response: `AccountOut`.

### `DELETE /accounts/{account_id}`

- Sets `status="disconnected"`.
- Non-demo: best-effort revoke of the Google refresh token; clears the stored token if revoked.
- `404` if not owned.
- Response: `AccountOut`.

### `POST /accounts/{account_id}/sync`

- `409` if account is disconnected.
- Demo: idempotently seeds the fixture.
- Real: refresh access token, list inbox metadata (cap 500), import unseen messages, classify.
- Response: `{"added": n, "status": "success|partial", "message": "..."}`.
- Rate limit: 6 per minute per user.

## Emails

### `GET /emails`

Query parameters:

| Parameter | Type | Default | Notes |
| --- | --- | --- | --- |
| `search` | string | — | Case-insensitive across subject/from name/from address/snippet |
| `category` | string | — | Exact category or `all` |
| `categories` | CSV string | — | Multi-category filter |
| `priority` | string | — | `RED`/`YELLOW`/`GREEN`/`N/A`/`all` |
| `reviewOnly` | bool | false | |
| `unreadOnly` | bool | false | |
| `sender` | string | — | Substring of address or name |
| `dateFrom` / `dateTo` | `YYYY-MM-DD` | — | Compared against UTC received date |
| `sort` | string | `newest` | `newest`, `oldest`, `priority`, `confidence`; unknown → newest |
| `page` | int ≥ 1 | 1 | Clamped to `[1, totalPages]` |
| `pageSize` | int 1–100 | 15 | |

Only emails belonging to **connected** accounts are returned. Response:

```json
{"items":[EmailListItem],"total":0,"page":1,"pageSize":15,"totalPages":1}
```

`EmailListItem` has no `body` field.

### `GET /emails/{email_id}`

- Response includes `body: ""` always.
- `404` if not owned or account disconnected.

### `GET /emails/{email_id}/classification`

- Response: `ClassificationOut` (effective override values if present).

### `PATCH /emails/{email_id}/classification`

Body (all optional):

```json
{"category":"Academic","priority":"RED","verdict":"correct"}
```

- `priority: null` is meaningful when explicitly provided (uses `model_fields_set`).
- Bulk categories force `priority: null`.
- Invalid category/priority → `422`.
- Adds a `feedback` row when `verdict` is provided.
- Returns effective classification; `isManualOverride` becomes true.

### `POST /emails/{email_id}/reclassify`

- Re-runs the rules engine and updates the stored `classifications` row.
- Preserves any manual override and feedback.
- Returns effective classification.

### `POST /emails/{email_id}/feedback`

Body: `{"verdict":"correct"|"incorrect"}`
- Creates/updates an override holding current effective category/priority plus the verdict, and appends a `feedback` row.
- Returns effective classification.

### `POST /emails/reset-demo`

- `204`. Deletes all `classification_overrides` and `feedback` rows for the user’s emails.

## Analytics

### `GET /analytics/summary`

```json
{
  "counts":{"RED":0,"YELLOW":0,"GREEN":0},
  "notApplicable":0,
  "needsReview":0,
  "academic":0,
  "jobCareer":0,
  "total":0,
  "unread":0,
  "categoryCounts":{"Personal":0,"...":0},
  "upcomingDeadlines":[
    {"emailId":"...","subject":"...","from":"...","deadline":"YYYY-MM-DD","confidence":0.8,"category":"...","priority":"RED"}
  ]
}
```

`upcomingDeadlines` includes only non-negative days until deadline, sorted ascending, capped at 6.

### `GET /analytics`

```json
{
  "priorityDistribution":[{"priority":"RED","count":0},{"priority":"YELLOW","count":0},{"priority":"GREEN","count":0},{"priority":"N/A","count":0}],
  "categoryDistribution":[{"category":"Personal","count":0}],
  "volumeByDay":[{"date":"YYYY-MM-DD","count":0}],
  "needsReview":0,
  "corrections":0,
  "correctionRate":0.0,
  "total":0
}
```

## Preferences

### `GET /preferences`

```json
{
  "defaultView":"priority",
  "theme":"light",
  "reviewThreshold":0.55,
  "aiConsent":false,
  "notifications":{"emailDigest":true,"highPriorityPush":true,"reviewReminders":true},
  "syncIntervalMinutes":30
}
```

### `PATCH /preferences`

All fields optional. Constraints:

- `reviewThreshold`: 0.0–1.0
- `syncIntervalMinutes`: 1–1440
- `notifications`: whole object replacement (not a deep merge)
- `aiConsent` change appends a `consent_records` row (`ai_processing`, version `1.0`)

`defaultView` and `theme` are free-form strings at the API layer (no enum validation).

## Data control

### `GET /data/export`

- Returns a JSON document (raw body, `application/json`) with:
  `exportedAt`, `user`, `preferences`, `accounts`, `emails`.
- Includes emails from **all** account statuses (connected or disconnected).
- Emails always have `body: ""`.
- Records `data.export` audit event.

### `DELETE /data`

- `204`. Deletes all `email_accounts` for the user (cascading mail data), resets preferences to defaults.
- Retains the user, sessions, consent records, and audit events.
- Records `data.delete` audit event.

## AI

### `GET /ai/status`

```json
{
  "enabled":false,
  "provider":null,
  "consentRequired":true,
  "consentVersion":"1.0",
  "consented":false,
  "strictSchemaValidation":true,
  "metadataOnly":true,
  "rulesAuthoritative":true
}
```

`provider` is reported only when AI is enabled.

### `POST /emails/{email_id}/ai/analyze`

- `403` if the user has not granted AI consent.
- `409` if AI is disabled or the provider is unavailable.
- `404` if the email is not owned/visible.
- `200` response:

```json
{
  "emailId":"...","provider":"mock","provenance":"mock-local-rules-engine",
  "applied":false,"consensus":true,"needsReview":false,
  "rulesResult":{...},"aiResult":{...},"recommended":{...},
  "generatedAt":"..."
}
```

`applied` is always `false`. On disagreement, `recommended` mirrors the rules result and `needsReview` is true.

## Rate limits

| Scope | Limit | Window | Key |
| --- | --- | --- | --- |
| Register | 10 | 1 hour | Client IP |
| Login | 20 | 5 minutes | Client IP |
| Demo login | 20 | 5 minutes | Client IP |
| Password reset request | 5 | 1 hour | Client IP |
| Password reset confirm | 5 | 1 hour | Client IP |
| Gmail sync | 6 | 1 minute | User ID |
| AI analyze | 10 | 1 minute | User ID |

Limits are per-process. Anonymous keys use the resolved client IP; forwarded headers are honored only from configured trusted proxies.

## Status code summary

| Code | Typical cause |
| --- | --- |
| 200 | Success |
| 201 | Registration |
| 202 | Password-reset request |
| 204 | Logout, session revoke, reset demo, data delete |
| 400 | Bad OAuth state, bad reset token, Gmail not configured |
| 401 | Missing/invalid/expired token, revoked session, bad credentials |
| 403 | Demo disabled, AI consent missing |
| 404 | Resource not found or not owned |
| 409 | Duplicate email, disconnected sync, AI disabled |
| 422 | Validation error, invalid category/priority |
| 429 | Rate limited |
