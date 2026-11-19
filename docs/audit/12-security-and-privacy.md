# 12 — Security and Privacy

## Security posture summary

The backend has a **solid security baseline** for its stage: Argon2id password hashing, signed JWTs, immediate server-side session revocation, strict ownership scoping, input sanitization in error responses, encrypted refresh tokens, explicit consent, and a fail-closed production configuration. It is **not fully hardened** for public production; the gaps are listed below.

## Authentication and authorization

| Control | Implementation |
| --- | --- |
| Password hashing | Argon2id (`argon2.PasswordHasher`) |
| Password policy | 10–200 chars, 3 of 4 character classes |
| Token type | JWT HS256, `Authorization: Bearer` |
| Token claims | `sub`, `jti`, `iat`, `exp` |
| Session validation | `user_sessions` row must exist, be unrevoked and unexpired |
| Logout | Revokes current session immediately |
| Password reset | Single-use nonce, TTL 30 min, revokes all sessions |
| Ownership scoping | Every email/account query filters by `user_id`; foreign resources return 404 |
| Demo mode | Gated by `DEMO_MODE`; disabled outside development |
| CSRF | Not applicable (no cookie-based auth) |

### Missing / partial controls

- No MFA.
- No email verification.
- No account lockout or exponential backoff beyond rate limiting.
- No refresh-token rotation for SmartMail’s own API tokens.
- No `iss`/`aud` validation on access tokens.
- No token denylist beyond session rows (adequate, but session rows grow unbounded unless pruned).
- No password history or breached-password check.

## Secrets and configuration

- `SECRET_KEY` signs JWTs and OAuth state.
- Production-like environments require a non-default secret ≥ 32 characters.
- `TOKEN_ENCRYPTION_KEY` is required outside development; development derives one from `SECRET_KEY`.
- Google client secrets come from environment variables.
- No secret is logged by application code.
- `.env.example` contains only placeholders.

### Production safety validator

`Settings._production_safety` refuses to boot when `production_like` and any of:

- `DEMO_MODE=true`
- weak/default `SECRET_KEY`
- missing `TOKEN_ENCRYPTION_KEY`
- missing Google client credentials
- `RATE_LIMIT_ENABLED=false`
- default SQLite `DATABASE_URL`

This is a strong fail-closed design, including for misspelled environment names.

## Data minimization and privacy

| Property | Status |
| --- | --- |
| Full email bodies stored | **No** — no body column; API returns `body: ""` |
| Gmail scope | `gmail.readonly` only |
| Gmail sync format | `format=metadata` only |
| Mailbox mutation | **None** |
| Refresh tokens at rest | Fernet-encrypted, key-versioned |
| AI external calls | **None** in this build |
| AI consent | Explicit, versioned, audited |
| AI output storage | Not stored; advisory only |
| Data export | User-scoped JSON |
| Data deletion | Deletes mailbox data and resets preferences |
| Audit trail | Security-relevant actions recorded |

### Privacy caveats

- Email metadata (sender, subject, snippet, recipients, timestamps) is still personal data.
- Snippets can contain sensitive content.
- `DELETE /data` retains the user account, sessions, consent records, and audit events. Full account deletion is not exposed.
- Export includes emails from disconnected accounts until deletion.
- No data-retention policy or automatic purge exists.
- Audit events may contain email addresses in `target` (e.g., login target) and metadata in `meta`.

## Encryption

- In transit: expected HTTPS at the deployment edge; the app itself does not enforce TLS or set HSTS.
- At rest: refresh tokens are Fernet-encrypted. Other data relies on database/storage encryption, which is not configured in the app.
- Password hashes: Argon2id.
- No application-level encryption for email metadata.

## Error handling and information leakage

- Validation errors strip `input` and `ctx`, preventing password/OAuth-code reflection.
- HTTP errors use `{"error":"http_error","detail":...}`.
- Login failures return a uniform message.
- Password-reset requests always return 202, preventing account enumeration.
- Foreign-resource access returns 404.
- No stack traces are returned by the handlers.

### Remaining leakage considerations

- Rate-limit responses reveal that a limit exists, not account existence.
- Registration returns 409 for an existing email, which **does** enable account enumeration at registration time. This is a common trade-off but worth noting.
- OAuth callback errors include provider error text such as HTTP status codes.

## Rate limiting and abuse resistance

- In-process fixed-window limiter.
- Anonymous scopes keyed by resolved client IP; authenticated scopes keyed by user ID.
- Forwarded headers trusted only when the direct peer is in `TRUSTED_PROXIES`.
- Limits: register 10/h, login 20/5m, demo 20/5m, reset 5/h, reset confirm 5/h, sync 6/m per user, AI 10/m per user.
- `Retry-After` header on 429.

### Limitations

- **Per-process**: multiple workers multiply the effective limit.
- No shared store (Redis) across instances.
- In-memory buckets are lost on restart.
- No global/per-account lockout.
- IP-based limits can affect users behind shared NAT.

## CORS and browser exposure

- `CORSMiddleware` uses `allow_origins=settings.cors_origin_list`.
- `allow_credentials=True` with explicit origins (not `*`).
- All methods/headers allowed.
- The web client stores the bearer token in `localStorage` (`smartmail.backend.token`), which is accessible to any XSS in the origin.
- No Content-Security-Policy or other security headers are set by the backend.

## Logging and audit

- `configure_logging` sets INFO-level basic logging.
- Application code avoids logging secrets or bodies.
- `audit_events` records: registration, login success/failure, logout, session revocation, password reset request/completion, account connect/disconnect/sync, classification override/feedback/reclassify/reset, preferences update, data export/delete, AI analysis.
- Audit writes occur in the same transaction as the action in most flows.

## Threat model highlights

| Threat | Mitigation | Residual risk |
| --- | --- | --- |
| Credential stuffing | Argon2id + login rate limit | No lockout/MFA; distributed attacks bypass per-IP limits |
| Token theft | Short-ish 12h expiry + revocable sessions | Long lifetime; token in localStorage; no device binding |
| Session replay after logout | Server-side revocation | None if DB is consistent |
| Cross-user data access | Ownership scoping + 404 | Low; tests cover isolation |
| Refresh-token theft | Encrypted at rest | Key compromise would expose tokens |
| OAuth CSRF | Signed state with audience + TTL + user binding | Low |
| Phishing classification evasion | Heuristic rules | Rules are bypassable |
| Prompt injection via email | Strict schema + advisory-only + no external provider | Low today; will need redaction before external AI |
| XSS stealing tokens | None in backend | High if frontend has XSS; localStorage storage |
| Brute force on reset tokens | 256-bit nonce + SHA-256 + TTL + rate limit | Low |
| Enumeration via registration | 409 on duplicate | Present by design |
| DoS via large sync | Cap 500 + rate limit | Sequential metadata fetches still expensive |

## Production hardening checklist

Not yet implemented:

- [ ] HTTPS/HSTS and security headers at the app or proxy layer
- [ ] MFA
- [ ] Email verification
- [ ] Account lockout/backoff
- [ ] Distributed rate limiting
- [ ] Refresh-token rotation for app sessions
- [ ] Token storage migration away from `localStorage` (httpOnly cookies or in-memory + refresh)
- [ ] Full account deletion endpoint
- [ ] Data-retention/purge policy
- [ ] Database encryption at rest / secret manager
- [ ] Structured logging, metrics, tracing, alerting
- [ ] Dependency and container scanning
- [ ] Penetration testing
- [ ] Privacy policy / consent UX review
