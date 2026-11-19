# 20 — Known Limitations and Unverified Areas

This document is intentionally explicit. Anything listed here should not be represented as working, production-ready, or verified without new evidence.

## Unverified in this audit

| Area | Status | Why it matters |
| --- | --- | --- |
| PostgreSQL | **Unverified** | Only SQLite was executed. JSON columns, timezone datetimes, migrations, and driver behavior are untested. `psycopg` is not declared in `pyproject.toml`. |
| Live Google OAuth | **Unverified** | Code and mocked tests exist; no real consent screen, token exchange, refresh, or revoke was performed. |
| Live Gmail API | **Unverified** | Pagination, quotas, error payloads, metadata shape, and attachment detection were not exercised against Google. |
| External AI provider | **Not applicable** | None exists; only the local mock. |
| Load/performance | **Not measured** | No benchmarks or stress tests. |
| Frontend tests | **Not run** | Contract verified by source reading only. |
| Migration execution | **Not run** | Tests use `create_all`, not Alembic. |
| Multi-worker behavior | **Not tested** | Rate limits and session checks were not exercised under multiple workers. |
| Browser security (XSS/token theft) | **Not tested** | Token is stored in `localStorage`. |
| Backup/restore | **Not tested** | No backup tooling audited. |
| Deployment/CI | **Not audited** | No deployment or workflow configuration was reviewed. |

## Product limitations (intentional)

- **Read-only Gmail.** No send, reply, forward, delete, archive, label, or modify operations exist.
- **Metadata only.** Full bodies are never fetched from Gmail or stored. `GET /emails/{id}` always returns `body: ""`.
- **No attachment download.** Only `hasAttachments` is recorded.
- **No external AI without consent.** AI is disabled by default and no external call exists.
- **Rules are authoritative.** AI output is advisory and never applied.
- **Demo data is fictional.** No real people, addresses, or messages are included.

## Functional limitations

### Sync
- Manual sync only; no scheduler or background job.
- `sync_interval_minutes` is stored but unused.
- Cap of 500 message IDs per sync; no incremental cursor/`historyId`.
- Messages beyond the cap may never be imported.
- Metadata fetches are sequential; large syncs are slow.
- No per-account sync lock; concurrent syncs can duplicate work.
- No retry/backoff for Gmail 429/5xx beyond returning an error.
- Disconnect revocation is best effort; failure does not block disconnect.

### Authentication
- No email verification.
- No MFA.
- No account lockout beyond rate limiting.
- Access tokens last 12 hours by default; no refresh rotation.
- No `iss`/`aud` on access tokens.
- No real Google sign-in; the UI’s “Google” action calls demo login.
- `google_sub` is unused by the OAuth flow.
- Password reset has no delivery channel in production.
- Registration reveals existing emails via 409.

### Data and privacy
- `DELETE /data` deletes mailbox data but retains the user, sessions, consent records, and audit events.
- No full account deletion endpoint.
- No retention/purge policy.
- No application-level encryption for email metadata at rest.
- Audit events may contain email addresses and metadata.
- Export is fully in memory.

### Analytics and email engine
- Email filtering/sorting/pagination happens in Python after loading all rows.
- Analytics scans all emails per request.
- No time-range analytics, per-sender analytics, or trend comparison.
- No thread grouping or bulk actions.
- No full-text search index.

### Classification
- Keyword/rule-based; can be evaded.
- English-centric.
- Confidence is heuristic, not calibrated.
- Real Gmail classification lacks body text (subject + snippet only).
- `has_attachments` and recipient data are not used in scoring.

### AI
- Mock provider echoes the rules engine, so “consensus” is tautological today.
- No external provider decision.
- No batch analysis.
- No stored AI history beyond audit metadata.
- No redaction pipeline (not needed until an external provider is added).

### Preferences and notifications
- `default_view` and `theme` are unvalidated strings.
- `PATCH /preferences` replaces the whole `notifications` object rather than deep-merging.
- Notification preferences have no delivery mechanism.

### Platform
- No background worker, queue, scheduler, or cron.
- No outbound email provider.
- Rate limiting is per-process.
- No cache.
- No observability stack (metrics/tracing/structured logs).
- SQLite default is unsuitable for concurrent production writes.
- PostgreSQL is unverified.

## Documentation limitations

- `backend/README.md` incorrectly says Google OAuth is stubbed (501). It is implemented.
- Prior test-count reporting (119) is stale; the current suite executes 169 tests.
- Some docs imply PostgreSQL support without execution evidence.
- `sync_interval_minutes` and notification preferences are documented as settings but are not acted upon.

## Explicit non-goals

- Sending or modifying email.
- Storing full message bodies.
- Training a model on user mail.
- Contacting an external AI provider without a deliberate, consented product decision.
- Mobile client audit.
- Frontend redesign.
- Deployment or infrastructure provisioning in this audit.

## How to treat this document

If a future task depends on one of the unverified areas, verify it first:

- PostgreSQL → run migrations and the full suite on a real instance.
- Gmail → perform a real OAuth connect, sync, and disconnect in a controlled environment.
- Performance → benchmark with representative mailbox sizes.
- Frontend → run the frontend test suite and an end-to-end browser check.

Until then, describe these areas as **unverified**, not as working.
