# 18 — Technical Debt Register

Prioritized register of known gaps. Severity reflects production impact, not code quality.

## P0 — Correctness / production blockers

| # | Item | Evidence | Impact | Suggested fix |
| --- | --- | --- | --- | --- |
| 1 | No outbound email | No mail provider; `devResetToken` only in dev | Password reset unusable in production; notifications cosmetic | Add transactional email provider + templates; send reset token out-of-band |
| 2 | No background sync | Sync runs inline in `POST /accounts/{id}/sync` | Long requests, timeouts, no scheduled refresh | Queue + worker + scheduler; expose job status |
| 3 | Gmail cap without cursor | `gmail_client.list_message_ids` starts from newest and stops at 500 | Mail beyond 500 may never import | Store `historyId`/cursor; incremental sync |
| 4 | PostgreSQL unverified | Only SQLite executed; `psycopg` not in deps | Production DB behavior unknown | Add driver, CI job, run migrations + suite on PostgreSQL |
| 5 | Stale OAuth documentation | `backend/README.md` says OAuth stubbed (501) | Misconfiguration risk; wrong operator expectations | Update README to match implemented OAuth |
| 6 | Token in `localStorage` | `apps/web/src/lib/http.ts` | XSS can steal bearer token | Move to httpOnly cookie or memory + refresh flow; add CSP |

## P1 — Scalability / reliability

| # | Item | Evidence | Impact | Suggested fix |
| --- | --- | --- | --- | --- |
| 7 | In-memory email filtering/pagination | `email_service.list_emails` loads all rows | Latency/memory grow with mailbox | SQL `WHERE`/`ORDER BY`/`LIMIT`; keyset pagination |
| 8 | In-memory analytics | `analytics_service` full scans | Repeated dashboard cost | SQL aggregation or cached counters |
| 9 | Per-process rate limiting | `core/ratelimit.py` | Limits multiply with workers; no cross-instance coordination | Redis-backed limiter |
| 10 | Sequential Gmail metadata fetches | `import_service` loop | Slow sync, timeout risk | Bounded concurrency + retry/backoff |
| 11 | No sync idempotency lock | Two sync requests can run concurrently | Duplicate work, contention | Per-account lock/idempotency key |
| 12 | No session/audit retention | No pruning job | Tables grow indefinitely | TTL cleanup job |
| 13 | No retry for revocation/sync | Best effort only | Stale credentials/provider state | Retry queue with backoff |

## P2 — Hardening / correctness

| # | Item | Evidence | Impact | Suggested fix |
| --- | --- | --- | --- | --- |
| 14 | No DB-level enums/checks | Models use free strings | Invalid values possible outside app | Add `CHECK` constraints or enums |
| 15 | Preferences validation incomplete | `default_view`/`theme` are free strings | Arbitrary values stored | Literal/enum validation |
| 16 | `notifications` PATCH replaces whole object | `preferences.py` assigns directly | Partial updates reset unspecified keys | Deep merge or per-field patch |
| 17 | `google_sub` unused | OAuth flow identifies via Gmail profile only | No real Google account linking | Populate/use `google_sub` if Google sign-in is added |
| 18 | No real Google sign-in | `loginWithGoogle` → `/auth/demo` | Misleading UI label | Implement OIDC or rename the action |
| 19 | `connect_gmail` non-demo guard | Raises when Google configured | Confusing direct-API behavior | Return OAuth URL or explicit redirect |
| 20 | `get_gmail_auth_url` not demo-gated | Requires Google creds even in demo backend | UI backend+demo connect fails | Document or branch on demo mode |
| 21 | `DELETE /data` retains audit/consent | Deletes accounts only | Not a full privacy erase | Add full account deletion + retention policy |
| 22 | 422 inconsistency | Classification validation raises `HTTPException(422)` → `http_error` | Clients may expect `validation_error` | Use a consistent validation error path |
| 23 | No email verification | Registration accepts any address | Spam/abuse, unreachable accounts | Verification flow |
| 24 | No MFA | — | Account takeover risk | TOTP/WebAuthn |
| 25 | No account lockout | Rate limit only | Distributed brute force | Lockout/backoff |
| 26 | 12-hour access tokens, no rotation | `ACCESS_TOKEN_EXPIRE_MINUTES=720` | Long theft window | Shorter tokens + refresh rotation |
| 27 | No `iss`/`aud` on access tokens | `create_access_token` | Token confusion risk | Add and validate claims |
| 28 | Registration enables enumeration | 409 on duplicate email | Account existence disclosure | Consider neutral response |

## P3 — Engineering / process

| # | Item | Evidence | Impact | Suggested fix |
| --- | --- | --- | --- | --- |
| 29 | No coverage gate | `pytest-cov` optional; no threshold | Coverage can regress silently | CI coverage threshold |
| 30 | No migration execution test | Tests use `create_all` | Migration drift risk | Migration round-trip test |
| 31 | No live integration tests | Gmail mocked only | Provider regressions | Sandbox/live checklist or recorded contracts |
| 32 | No observability | No metrics/tracing/structured logs | Hard to operate | Add OpenTelemetry/metrics/log correlation |
| 33 | No CI configuration audited | No workflow files found | Quality gates unclear | Add CI for tests, lint, types, security |
| 34 | No frontend tests run | Out of scope | Contract drift risk | Contract tests against backend |
| 35 | Test count documentation drift | 119 claimed vs 169 executed | Misleading reporting | Update docs; derive counts automatically |
| 36 | No load tests | — | Capacity unknown | Benchmark list/sync/analytics |
| 37 | `audit_events.user_id` unindexed | Model lacks index | Slow per-user audit queries | Add index if queried |
| 38 | Export fully in memory | `data.py` builds full JSON | Memory risk | Stream or paginate export |
| 39 | No CORS/security headers hardening | Only CORS middleware | Missing HSTS/CSP/etc. | Add at proxy/app layer |
| 40 | Development defaults in code | `config.py` defaults | Safe due to validator, but risky | Keep; document clearly |

## Documentation debt

| Item | Status |
| --- | --- |
| `backend/README.md` OAuth-stub claim | **Incorrect** — OAuth is implemented |
| Test count in prior reports | **Outdated** — 169 now |
| PostgreSQL “supported” claims | **Unverified** |
| `sync_interval_minutes` meaning | Stored but unused — docs should say so |
| Notification preferences | Stored but no delivery — docs should say so |
