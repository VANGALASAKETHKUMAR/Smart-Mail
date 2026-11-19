# 19 — Roadmap

This is a suggested sequencing based on the audit findings. It is not a commitment or an implementation plan approved by the project owner.

## Guiding principles

1. Preserve the privacy model: read-only Gmail, metadata-only storage, no body persistence.
2. Keep the rules engine authoritative; AI remains advisory.
3. Verify claims before calling them done (especially PostgreSQL and live Gmail).
4. Prefer operational correctness before new surface area.

## Phase A — Truth and documentation (immediate)

**Goal:** make the repository’s claims match reality.

- [ ] Fix `backend/README.md` OAuth section (remove “stubbed 501”; document the implemented flow and required credentials).
- [ ] Update test-count claims to the executed total (169) and note parametrization.
- [ ] Mark PostgreSQL as “configurable, unverified” in docs.
- [ ] Document that `sync_interval_minutes` is stored but unused.
- [ ] Document that notification preferences have no delivery yet.
- [ ] Document the Gmail 500-message cap limitation.

**Exit criteria:** no known doc/code contradictions in the audited areas.

## Phase B — Production safety (P0)

**Goal:** make the service operable and safe for a limited pilot.

- [ ] Add an outbound email provider (reset tokens, verification, security alerts).
- [ ] Verify PostgreSQL end-to-end:
  - add `psycopg` (or chosen driver) dependency
  - run `alembic upgrade head`
  - run the full test suite against PostgreSQL
  - add a CI job
- [ ] Add a background worker + scheduler:
  - scheduled sync using `sync_interval_minutes`
  - sync job status endpoint
  - retry/backoff for Gmail 429/5xx
- [ ] Add a per-account sync lock/idempotency key.
- [ ] Add session/audit retention cleanup.
- [ ] Add observability: structured logs, request latency, sync duration, error rate, basic alerts.
- [ ] Move web token storage away from `localStorage` (httpOnly cookie or memory + refresh).
- [ ] Add security headers/CSP at the edge.

**Exit criteria:** password reset works without a dev token; PostgreSQL CI is green; sync can run unattended; failures are observable.

## Phase C — Scale and correctness (P1)

**Goal:** support larger inboxes and multiple workers.

- [ ] Move email filtering/sorting/pagination into SQL.
- [ ] Add compound indexes for common list queries.
- [ ] Precompute or cache analytics summaries.
- [ ] Implement Gmail incremental sync (`historyId` or cursor) to handle >500 messages.
- [ ] Parallelize Gmail metadata fetches with bounded concurrency.
- [ ] Replace in-process rate limiting with a shared store for multi-worker deployments.
- [ ] Load-test `GET /emails`, `GET /analytics`, and sync at 1k/10k/50k messages.
- [ ] Stream or paginate data export.

**Exit criteria:** acceptable p95 latency at target mailbox sizes; sync handles large inboxes; multi-worker limits are coherent.

## Phase D — Account and privacy hardening (P2)

**Goal:** complete the account lifecycle and privacy controls.

- [ ] Email verification.
- [ ] MFA (TOTP/WebAuthn).
- [ ] Account lockout/backoff.
- [ ] Shorter access tokens + refresh rotation (or httpOnly session cookies).
- [ ] Add `iss`/`aud` to access tokens.
- [ ] Full account deletion (including audit/consent retention policy).
- [ ] Data-retention/purge policy.
- [ ] Validate `defaultView`/`theme`; deep-merge notifications.
- [ ] Add DB-level checks/enums for constrained fields.
- [ ] Decide on real Google sign-in vs. removing the “Google” label from demo login.

**Exit criteria:** account lifecycle is complete; privacy rights are enforceable; token handling is hardened.

## Phase E — AI provider decision (deferred)

**Goal:** only if the product owner chooses to enable external AI.

- [ ] Select provider with privacy review.
- [ ] Add redaction/minimization pipeline.
- [ ] Add provider timeout, retry, and cost controls.
- [ ] Extend audit metadata for provider/model/version.
- [ ] Add evaluation dataset and quality metrics.
- [ ] Keep rules authoritative and `applied=false` until explicitly re-scoped.

**Exit criteria:** external AI is consent-gated, redacted, observable, and never authoritative without a deliberate product decision.

## Phase F — Product expansion (only after B–D)

Potential items, all currently out of scope:

- Incremental/background sync UX with progress.
- Notification delivery honoring preferences.
- Thread/conversation views.
- Mobile client alignment.
- Deployment automation and infrastructure-as-code.
- Accessibility and performance polish.

## Sequencing rationale

- **A first** because stale documentation caused a real misunderstanding about OAuth.
- **B before C** because scaling a system that cannot reset passwords or run unattended is premature.
- **C before D** only if user growth demands it; otherwise D can run in parallel.
- **E last** because no external provider decision exists and the current mock is safe.
- **F last** because the read-only core should be stable first.

## Acceptance metrics to define

- Sync success rate and p95 duration.
- Percentage of mailboxes fully synced (cap/cursor coverage).
- Password-reset completion rate.
- API p95 latency by endpoint.
- Error rate by status code.
- Rate-limit false positives.
- Classification correction rate.
- Test coverage for `app/services` and `app/api`.
- PostgreSQL and live-Gmail verification status.
