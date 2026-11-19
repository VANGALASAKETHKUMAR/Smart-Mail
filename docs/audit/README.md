# SmartMail AI — Backend Audit

**Audit date:** 2026-11-01
**Repository:** `D:\project\smart-mail`
**Scope:** `backend/` (FastAPI service), its database schema, tests, configuration, and the existing web client contract
**Auditor method:** Static source review + execution of the existing backend test suite. No production system, live Gmail account, PostgreSQL instance, or external AI provider was accessed.

## Purpose

This audit documents what the SmartMail AI backend actually does today, how it is structured, what is verified, and what remains incomplete or risky. It is intended to be a factual reference for planning — not a redesign proposal and not a deployment sign-off.

## Evidence standard

| Claim type | How it was verified |
| --- | --- |
| Code behavior | Read directly from `backend/app/**` |
| API contract | Read from route modules + Pydantic schemas; compared with `apps/web/src/lib/backend-api.ts` |
| Database schema | Read from SQLAlchemy models + both Alembic revisions |
| Test results | Executed `backend/.venv/Scripts/python.exe -m pytest` |
| Gmail / AI integrations | Source review only; **not** exercised against live providers |
| PostgreSQL compatibility | **Not verified** — only SQLite was executed |
| Performance | **Not benchmarked** — observations are code-level only |

## Test execution result

```text
169 passed in 25.48s
```

Run on Windows with the repository virtual environment. Tests use a throwaway SQLite database (`backend/test_smartmail.db`) configured in `backend/tests/conftest.py`; no production data was touched. The 169 total is higher than the 150 `def test_` declarations because several tests are parametrized.

## Executive verdict (short)

The backend is a coherent, privacy-conscious, well-tested FastAPI service for **read-only Gmail metadata ingestion, deterministic rule-based classification, manual correction/feedback, analytics, and an advisory AI interface**. It is suitable for local development, demos, and continued product work.

It is **not yet production-complete**: there is no background sync, no email delivery for password reset or notifications, no real external AI provider, no verified PostgreSQL run, no verified live Gmail run, and several scalability and hardening gaps are documented in this audit.

## Document index

| # | Document | What it covers |
| --- | --- | --- |
| — | [README.md](README.md) | This file: scope, evidence, verdict, index |
| 01 | [01-executive-summary.md](01-executive-summary.md) | Findings, readiness, top risks |
| 02 | [02-system-architecture.md](02-system-architecture.md) | Layers, request flow, startup, module map |
| 03 | [03-file-inventory.md](03-file-inventory.md) | Every backend file and its role |
| 04 | [04-database-erd.md](04-database-erd.md) | Tables, columns, relationships, migrations |
| 05 | [05-api-reference.md](05-api-reference.md) | All endpoints, payloads, errors, limits |
| 06 | [06-auth-and-sessions.md](06-auth-and-sessions.md) | Registration, login, JWT, sessions, reset |
| 07 | [07-gmail-integration.md](07-gmail-integration.md) | OAuth, token storage, sync, limits |
| 08 | [08-email-engine.md](08-email-engine.md) | Queries, filters, overrides, feedback, export |
| 09 | [09-classification-engine.md](09-classification-engine.md) | Rules, precedence, confidence, deadlines |
| 10 | [10-ai-analysis.md](10-ai-analysis.md) | Consent, mock provider, schema, merge semantics |
| 11 | [11-analytics.md](11-analytics.md) | Summary and analytics computation |
| 12 | [12-security-and-privacy.md](12-security-and-privacy.md) | Auth, secrets, data handling, threats |
| 13 | [13-testing-report.md](13-testing-report.md) | Suite composition, result, coverage gaps |
| 14 | [14-performance-and-scalability.md](14-performance-and-scalability.md) | Hot paths, complexity, scaling limits |
| 15 | [15-background-tasks.md](15-background-tasks.md) | What is synchronous, what is missing |
| 16 | [16-frontend-contract.md](16-frontend-contract.md) | Demo vs backend clients, mismatches |
| 17 | [17-feature-matrix.md](17-feature-matrix.md) | Implemented / partial / absent features |
| 18 | [18-technical-debt.md](18-technical-debt.md) | Prioritized debt register |
| 19 | [19-roadmap.md](19-roadmap.md) | Suggested sequencing to production |
| 20 | [20-known-limitations.md](20-known-limitations.md) | Explicit non-goals and unverified areas |

## Key discrepancies found

1. **Outdated backend README.** `backend/README.md` states “Google OAuth is intentionally stubbed (501) until Phase 5 credentials exist.” The code does **not** stub OAuth: `app/services/google_oauth.py` implements the authorization-code flow, and `POST /accounts/gmail/auth-url` + `POST /accounts/gmail/callback` are live. No route returns 501.
2. **Historical test count.** Earlier project reporting claimed 119 passing tests. The current suite executes **169** passing tests.
3. **No PostgreSQL evidence.** Documentation names PostgreSQL as the production target, but no PostgreSQL run, migration test, or CI evidence exists in the repository.

## Important constraints observed by the code

- Gmail is **read-only** (`gmail.readonly` only). No send, reply, forward, delete, archive, or modify calls exist.
- Email **bodies are never persisted**. `email_messages` has no body column; `GET /emails/{id}` always returns `body: ""`.
- External AI is **not contacted**. Only the deterministic local `mock` provider exists.
- The rules engine is **authoritative**; AI output is advisory and never written to storage.
- Production/staging configuration is **fail-closed** and refuses to boot with development defaults.

## How to reproduce the verification

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest
```

Expected: `169 passed`. The run creates/uses `backend/test_smartmail.db` and does not touch `backend/smartmail.db`.
