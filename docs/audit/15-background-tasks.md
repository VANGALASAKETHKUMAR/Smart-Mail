# 15 — Background Tasks and Asynchronous Work

## Finding

**There are no background tasks, workers, schedulers, queues, or cron jobs in the backend.** All work happens synchronously inside HTTP requests.

## Evidence

- No Celery, RQ, Dramatiq, APScheduler, arq, or similar dependency in `backend/pyproject.toml`.
- No `BackgroundTasks` usage in route modules.
- No worker entry point or task module.
- `POST /accounts/{account_id}/sync` performs token refresh, Gmail pagination, metadata fetches, classification, and database writes inline.
- `user_preferences.sync_interval_minutes` is stored and returned but **never read by any scheduler or sync logic**.

## What is synchronous

| Operation | Where | Notes |
| --- | --- | --- |
| Gmail OAuth code exchange | `POST /accounts/gmail/callback` | External HTTP inline |
| Gmail token refresh | `POST /accounts/{id}/sync` | External HTTP inline |
| Gmail message listing | `POST /accounts/{id}/sync` | Up to 10 list requests inline |
| Gmail metadata fetch | `POST /accounts/{id}/sync` | One request per unseen message, sequential |
| Classification | sync / reclassify / import | Pure CPU, inline |
| Analytics | `GET /analytics*` | Full scan inline |
| Data export | `GET /data/export` | Full serialization inline |
| Audit writes | various | Same transaction |

## What is missing

### 1. Scheduled mailbox sync
`sync_interval_minutes` exists in preferences (default 30) but nothing consumes it. Users must press sync manually. Mailboxes will not refresh automatically.

### 2. Outbound email
There is no mail provider. Consequences:

- Password-reset tokens cannot be delivered in production.
- `emailDigest`, `highPriorityPush`, and `reviewReminders` notification preferences are stored but never acted on.
- No verification emails, no security alerts.

### 3. Notification delivery
No push, email, SMS, or webhook delivery exists for high-priority mail or review reminders.

### 4. AI batch processing
AI analysis is one email per explicit request. There is no batch/queue processing, and no external provider to call.

### 5. Cleanup/maintenance jobs
- No pruning of expired/revoked `user_sessions`.
- No pruning of old `audit_events` or `sync_events`.
- No cleanup of orphaned or disconnected-account data.
- No retry queue for failed syncs or revocations.

### 6. Webhooks / push
No Gmail Pub/Sub or push notification handling. New mail is discovered only when a sync is triggered.

## Implications

| Area | Impact |
| --- | --- |
| UX | Manual sync only; stale inbox between presses |
| Reliability | Long syncs can hit request timeouts; no retry/backoff |
| Password reset | Not usable in production without email delivery |
| Notifications | Preferences are cosmetic today |
| Scalability | Sync cost is paid by the requesting worker/thread |
| Observability | No job status, progress, or failure tracking beyond `sync_events` |
| Data hygiene | Session/audit tables grow indefinitely |

## Recommended architecture (not implemented)

1. **Job queue + worker** (e.g., Celery/RQ/arq + Redis, or a managed queue).
2. **Scheduled sync** per account using `sync_interval_minutes`, with jitter and backoff.
3. **Sync job state** (`queued/running/succeeded/failed/partial`) exposed via API.
4. **Outbound email service** for password reset, verification, digests, and alerts.
5. **Notification dispatcher** honoring user preferences.
6. **Maintenance jobs** for session/audit retention and data cleanup.
7. **Retry policy** with exponential backoff for Gmail 429/5xx and revocation failures.
8. **Gmail push notifications** (Pub/Sub) as a later optimization.
9. **Idempotency keys** for sync jobs to prevent duplicate concurrent runs per account.

## Current operational guidance

Until background processing exists:

- Run a single worker to keep rate limits predictable.
- Trigger syncs explicitly and avoid very large inboxes (cap 500, sequential fetch).
- Do not rely on password reset in production.
- Treat notification preferences as not yet functional.
- Monitor `sync_events` for partial/failed syncs.
