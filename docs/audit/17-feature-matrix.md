# 17 — Feature Matrix

Legend: **Yes** = implemented and verified by source/tests; **Partial** = implemented with a known gap; **No** = absent; **N/V** = not verified live.

## Authentication and account

| Feature | Backend | Web UI | Notes |
| --- | --- | --- | --- |
| Email/password registration | Yes | Yes | Argon2id; 10–200 chars, 3-of-4 classes |
| Login | Yes | Yes | JWT bearer |
| Demo login | Yes | Yes | `/auth/demo`; UI labels it Google |
| Real Google sign-in | No | No | `loginWithGoogle` maps to demo login |
| Logout | Yes | Yes | Revokes current session |
| List/revoke sessions | Yes | No | API only |
| Password reset request | Yes | No | No UI contract method |
| Password reset confirm | Yes | No | No UI contract method |
| Reset token delivery | Partial | No | Dev-only inline token; no email |
| Email verification | No | No | — |
| MFA | No | No | — |
| Account deletion | No | No | Only mailbox data deletion |
| Preferences | Yes | Yes | Partial validation |
| AI consent | Yes | Yes | Versioned consent record |

## Gmail and mail

| Feature | Backend | Web UI | Notes |
| --- | --- | --- | --- |
| Gmail OAuth connect | Yes | Yes | Code implemented; live N/V |
| Read-only scope | Yes | Yes | `gmail.readonly` only |
| Metadata sync | Yes | Yes | `format=metadata` |
| Full body storage | No | No | By design |
| Attachment download | No | No | Only `hasAttachments` flag |
| Send/reply/forward | No | No | Product restriction |
| Delete/archive/modify mail | No | No | Product restriction |
| Sync cap | Yes | Yes | 500 messages per run |
| Incremental cursor | No | No | No `historyId` |
| Background/scheduled sync | No | No | Manual only |
| Push notifications | No | No | — |
| Demo mailbox | Yes | Yes | Shared fixture |
| Disconnect account | Yes | Yes | Best-effort token revoke |
| Sync history | Yes | Yes | Last 20 events |

## Email experience

| Feature | Backend | Web UI | Notes |
| --- | --- | --- | --- |
| List/detail | Yes | Yes | Detail body empty |
| Search (metadata) | Yes | Yes | Subject/from/snippet |
| Category filter | Yes | Yes | Single + multi |
| Priority filter (incl. N/A) | Yes | Yes | — |
| Review-only filter | Yes | Yes | — |
| Unread filter | Yes | Yes | — |
| Sender filter | Yes | Yes | — |
| Date range filter | Yes | Yes | UTC date |
| Sort newest/oldest/priority/confidence | Yes | Yes | — |
| Pagination | Yes | Yes | 1–100 page size |
| Manual override | Yes | Yes | Separate override table |
| Feedback | Yes | Yes | Correct/incorrect |
| Reclassify | Yes | Yes | Rules engine rerun |
| Reset demo overrides | Yes | Yes | Deletes overrides + feedback |
| Thread grouping | No | No | — |
| Bulk actions | No | No | Read-only product |

## Classification

| Feature | Backend | Web UI | Notes |
| --- | --- | --- | --- |
| Deterministic rules engine | Yes | Yes | `rules-1.0.0` |
| 11 categories | Yes | Yes | Shared constants |
| Priority + N/A | Yes | Yes | Bulk categories null |
| Confidence | Yes | Yes | Heuristic, not calibrated |
| Explanation/action | Yes | Yes | — |
| Deadline detection | Yes | Yes | Explicit + relative; ambiguous flagged |
| Review flag | Yes | Yes | Threshold 0.55 |
| JS/Python parity | Yes | Yes | Shared fixtures |
| Learned model | No | No | — |

## AI

| Feature | Backend | Web UI | Notes |
| --- | --- | --- | --- |
| AI status | Yes | Yes | Disabled by default |
| Explicit consent | Yes | Yes | 403 without consent |
| Strict schema validation | Yes | Yes | `extra="forbid"` |
| External provider | No | No | Mock only |
| Advisory analysis | Yes | Yes | `applied=false` |
| Rules authoritative | Yes | Yes | On disagreement rules win |
| AI writes to storage | No | No | By design |
| Batch AI | No | No | — |

## Analytics and data rights

| Feature | Backend | Web UI | Notes |
| --- | --- | --- | --- |
| Dashboard summary | Yes | Yes | — |
| Priority/category distributions | Yes | Yes | — |
| Volume by day | Yes | Yes | — |
| Upcoming deadlines | Yes | Yes | Top 6 future |
| Correction count/rate | Yes | Yes | Incorrect overrides |
| Time-range analytics | No | No | — |
| Export data | Yes | Yes | Raw JSON |
| Delete mailbox data | Yes | Yes | Retains user/audit |
| Full account deletion | No | No | — |
| Retention policy | No | No | — |

## Platform and operations

| Feature | Status | Notes |
| --- | --- | --- |
| SQLite support | Yes | Default; tested |
| PostgreSQL support | Partial | Configurable; **unverified**; `psycopg` not declared |
| Alembic migrations | Yes | Two revisions; not execution-tested in this audit |
| Background worker | No | — |
| Outbound email | No | — |
| Distributed rate limiting | No | In-process only |
| Observability | No | No metrics/tracing/structured logs |
| CI/CD | Not found | No workflow files audited |
| Deployment config | No | No container/orchestration files audited |
| Mobile client | Not audited | Out of scope |
| Frontend tests | Not run | Out of scope for this audit |
| Security scanning | No | Not run |
