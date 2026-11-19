# 13 — Testing Report

## Execution

**Command**

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest
```

**Result (2026-11-01)**

```text
169 passed in 25.48s
```

No failures, errors, skips, or xfails were reported. The run used the repository virtual environment and a throwaway SQLite database.

## Test environment

From `backend/tests/conftest.py`:

- `DATABASE_URL=sqlite:///./test_smartmail.db`
- `ENVIRONMENT=test`
- `SECRET_KEY` set to a test value
- `DEMO_MODE=true`
- Tables are dropped and recreated per test.
- The in-process rate limiter is cleared between tests.

This makes the suite safe to run repeatedly and isolated from `backend/smartmail.db`.

## Suite composition

| File | Declared `def test_` | Focus |
| --- | --- | --- |
| `test_accounts.py` | 6 | Account listing, connect, disconnect, sync, ownership |
| `test_ai.py` | 15 | AI status, consent gating, mock provider, merge semantics, errors |
| `test_analytics.py` | 5 | Summary and analytics totals |
| `test_auth.py` | 15 | Register/login/logout/sessions/password reset |
| `test_classification.py` | 9 | Rules engine behavior |
| `test_client_ip.py` | 13 | Trusted proxy and forwarded-header handling |
| `test_data.py` | 3 | Export and delete |
| `test_datetime_utc.py` | 6 | UTC normalization |
| `test_emails.py` | 9 | List/detail/filter/sort/pagination/override/feedback |
| `test_gmail_integration.py` | 35 | OAuth, encryption, sync, cap/partial, revocation, errors |
| `test_health.py` | 2 | Health endpoint |
| `test_isolation.py` | 3 | Cross-user isolation |
| `test_parity.py` | 4 | Shared classification fixtures |
| `test_preferences.py` | 4 | Preferences and consent records |
| `test_production_config.py` | 15 | Production safety validation |
| `test_validation_errors.py` | 6 | 422 sanitization |
| **Total declared** | **150** | |
| **Executed** | **169** | Parametrization adds 19 cases |

## What is well covered

### Authentication and sessions
- Registration, duplicate email, password policy.
- Login success/failure, inactive users.
- Demo login enabled/disabled.
- Logout revocation and session listing/revocation.
- Password-reset request/confirm, expiry, single-use, session invalidation.
- JWT validation and missing/revoked sessions.

### Ownership isolation
- Users cannot read, modify, or delete another user’s accounts/emails.
- Foreign resources return 404.

### Gmail integration (mocked)
- OAuth state signing/verification and expiry.
- Code exchange, refresh, rotation.
- Token encryption/decryption and key ring behavior.
- Metadata parsing (from/to/subject/date/flags/attachments).
- Pagination, cap, partial sync, non-advancing tokens.
- Idempotent import.
- Disconnect and revocation.
- Error mapping for 401/429/other.

### Classification
- Category/priority outcomes for representative cases.
- Bulk category priority nulling.
- Deadline detection, including ambiguous phrases.
- Review threshold behavior.
- Fixture parity.

### Configuration safety
- Production/staging/unknown environments reject insecure defaults.
- Secret strength, demo mode, encryption key, Google credentials, rate limit, DB URL checks.
- Environment name normalization.

### Error and validation handling
- 422 payload omits submitted values.
- Consistent error envelope.

## What is not covered

| Area | Status |
| --- | --- |
| PostgreSQL | **Not tested** |
| Live Google OAuth/Gmail | **Not tested** (mocked only) |
| External AI provider | **Not applicable** (none exists) |
| Frontend test suite | **Not run** in this audit |
| Load/performance/stress | **Not tested** |
| Migration upgrade/downgrade on a real database | **Not tested** |
| Backup/restore | **Not tested** |
| Multi-worker rate limiting | **Not tested** |
| Browser/XSS/token-storage behavior | **Not tested** |
| Accessibility/mobile | Out of scope |
| Security scanning (SAST/DAST/dependency audit) | **Not run** |
| Coverage measurement | **Not run** in this audit (pytest-cov is available) |

## Observations and risks

1. **Mocked integration is not live proof.** `test_gmail_integration.py` is extensive, but it validates the code against simulated HTTP responses. Google’s actual behavior, consent screen, quota errors, and response quirks remain unverified.
2. **SQLite-only evidence.** The suite exercises SQLite. PostgreSQL-specific behavior (JSON, timezone-aware datetimes, batch migrations, constraint errors) is untested.
3. **No migration test.** Tests create tables with `Base.metadata.create_all`, not by running Alembic. Migration correctness is inferred from source review, not execution.
4. **No coverage threshold.** `pytest-cov` is an optional dependency, but no coverage gate is configured in `pyproject.toml`.
5. **No concurrency tests.** Session revocation, sync idempotency, and rate limiting are tested sequentially.
6. **Test count drift.** Prior reporting claimed 119 tests; the suite now executes 169. Documentation should be updated to avoid stale quality claims.

## Recommended additions

- PostgreSQL CI job that runs `alembic upgrade head` and the full suite.
- A migration round-trip test (`upgrade head` → `downgrade base` → `upgrade head`) on SQLite and PostgreSQL.
- Contract tests against a recorded/live Google sandbox (or a documented manual verification checklist).
- Coverage report with a minimum threshold for `app/services` and `app/api`.
- Load test for `GET /emails` and `POST /accounts/{id}/sync` at realistic mailbox sizes.
- Frontend unit/integration tests for `backend-api.ts` against a running backend.
- Security scanning in CI.
