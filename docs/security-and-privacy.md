# Security & Privacy

Security and privacy are core product features, not follow-ups.

## Gmail permissions

- Only the minimum scope is requested: **`gmail.readonly`** — no `openid`/`email`
  scopes, no send, reply, forward, delete, archive, or label-changing scopes or code
  paths. The mailbox identity is resolved with that same read-only token from the
  Gmail `users/me/profile` endpoint, so no extra identity scope is needed.
- Google **sign-in** and **Gmail connection** are separate: signing in with Google
  does not grant mailbox access. The user must explicitly connect Gmail.
- OAuth is authorization-code flow with a short-lived, user-bound signed `state`.
  The browser callback lands on the web app, which forwards the one-time `code` to
  the backend where the exchange happens **server-side**; the code is never logged.

## Sync bounds

- Inbox listing follows `nextPageToken` up to a documented, configurable cap
  (`GMAIL_SYNC_CAP`, default 500 messages). A sync that stops at the cap reports
  `status: "partial"` rather than claiming completeness; provider errors abort the
  sync and are never reported as success. Sync is idempotent (no duplicate records).

## Data minimization

Stored per email: provider message/thread id, sender name + address, recipient
summary, subject, received timestamp, unread flag, and the classification result.
**Full bodies are not persisted by default.** Bodies are fetched on demand and held
in memory only for the active request.

Users can export and delete all their data, and disconnect Gmail at any time.

## Validation errors

- 422 responses return only static `{ type, loc, msg }` feedback. Pydantic's raw
  `input`/`ctx` fields are stripped globally (`app/main.py`) so passwords, emails,
  and OAuth codes are never reflected back to clients, into logs, or into test
  output.

## Authentication & sessions

- Passwords are hashed with **Argon2id** and must satisfy the enforced policy:
  10–200 characters with at least three of uppercase/lowercase/number/symbol.
  The same policy governs registration and password reset.
- Access tokens are short-lived (default 720 min) HS256 JWTs **bound to a
  server-side session**: the `jti` claim references a `user_sessions` row. Logout
  revokes that row immediately (the token stops working before it expires);
  password change revokes **all** of the user's sessions; users can list and
  revoke individual devices (`GET/DELETE /auth/sessions`).
- Password-reset tokens are single-use opaque nonces (only the SHA-256 hash is
  stored) that expire after `PASSWORD_RESET_TOKEN_TTL_MINUTES` (default 30).
  Today (not yet implemented on the client) the token is returned inline as
  `devResetToken` **only** in `development`/`test`; production will send it
  out-of-band via email.
- **Cookie-based auth is not implemented and is out of scope for the current
  builds.** The API uses `Authorization: Bearer` only, so CSRF is not applicable
  to this surface today. Options for a future cookie auth were reviewed
  (HttpOnly + SameSite=Lax/Strict, CSRF token, `__Host-` prefix, Secure in
  production) but the decision is deliberately deferred to a design task — the
  mobile client also cannot rely on cookies.
- Failed logins are audited; login, registration, demo login, password-reset,
  AI analysis, and Gmail sync are rate limited (see below).

## Rate limits

- Sensitive endpoints are rate limited with a dependency-free in-process
  fixed-window limiter (`app/core/ratelimit.py`): register 10/hr, login 20/5min,
  demo login 20/5min, password reset 5/hr (both routes), AI analysis 10/min
  (per user), Gmail sync 6/min (per user).
- A denied request returns a consistent `429` body with a `Retry-After` header.
  Limits are keyed by client IP for anonymous routes and by user id for
  authenticated ones. The limiter is **per process**: a multi-worker deployment
  or a reverse proxy must account for multiplied limits and shuffled client IPs
  (documented in the limiter module). No external dependency (e.g. Redis) is
  introduced unless a deployment actually needs distributed counters.
- Enabled by default; `RATE_LIMIT_ENABLED=false` disables it for local demos.

## Credentials

- Gmail refresh tokens are encrypted at rest with Fernet using a key-versioned
  ciphertext format (`k<fingerprint>:<token>`). Key rotation keeps old keys in
  `TOKEN_ENCRYPTION_KEYS` for decryption, so stored tokens are **never** made
  unreadable by a rotation; legacy pre-versioning tokens decrypt with any ring
  key. Tokens that fail to decrypt are reported honestly as a reconnect signal.
- If Google rotates a refresh token during sync, the new token is persisted
  (re-encrypted) immediately.
- Disconnecting a Gmail account revokes the refresh token at the provider
  (best-effort) and clears the stored credential only on successful revocation.
- Refresh tokens, access tokens, and OAuth client secrets never reach web or
  mobile clients.
- Gmail OAuth client credentials are validated against the minimum-scope contract
  (`gmail.readonly` only) on every auth request.
- Never log passwords, tokens, authorization codes, or email bodies.

## Production startup guard

- With `ENVIRONMENT=production|staging` the process refuses to boot unless
  `DEMO_MODE=false`, `SECRET_KEY` is a strong non-`dev-` value, `TOKEN_ENCRYPTION_KEY`
  is set, Google OAuth credentials are configured, `RATE_LIMIT_ENABLED=true`, and
  `DATABASE_URL` is a real database (not the default SQLite). Development/test
  keep the zero-config demo defaults. See `_production_safety` in
  `app/core/config.py`.

## AI safety (Phase 6)

- Email content is **untrusted input**. Instructions embedded in an email must never
  override app rules, exfiltrate secrets, or trigger actions.
- AI output is validated against a strict schema and can never directly change
  mailbox state.
- External AI is disabled by default and requires explicit, versioned user consent.
  Consent is enforced **server-side**: the analysis endpoint returns 403 until the
  owner grants `aiConsent`, and every grant/revocation is recorded.
- Only the local deterministic **mock** provider exists in this build; no data ever
  leaves the process. A real provider would be added behind the same interface
  (deferred decision) sending only the minimum necessary metadata.
- On any disagreement AI loses: the rules engine result is `recommended` and the
  message is flagged `needsReview`. AI output is advisory only (`applied: false`).

## Checklist

- [ ] Backend validates all input.
- [ ] Every account/email/classification/preference query is owner-scoped.
- [ ] Parameterized ORM queries only.
- [ ] CORS restricted to explicit origins.
- [ ] Security headers set.
- [ ] Errors never leak stack traces.
- [x] Rate limiting on sensitive endpoints.
- [x] Server-side sessions bound to JWTs; logout and password change revoke tokens.
- [x] Enforced password policy; single-use, expiring reset nonces.
- [x] Encrypted at-rest tokens with key versioning and rotation support.
- [x] Production/non-dev startup guard against insecure defaults.
