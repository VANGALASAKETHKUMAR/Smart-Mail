# 14 — Performance and Scalability

## Status

**No benchmarks or load tests were run.** This document is a code-level analysis of hot paths and scaling limits, not measured performance.

## Request hot paths

### `GET /emails`

```text
_load_emails()
  → SELECT all EmailMessage rows for the user's connected accounts
  → eager-load classification + override
_matches() over every row (Python)
sort in Python
paginate in Python
serialize page
```

Complexity: **O(n)** memory and time per request, where `n` is the user’s total stored mail. Pagination does not reduce database work.

Implications:

- A 10,000-message mailbox loads 10,000 rows for a 15-item page.
- Sorting by priority/confidence adds Python sort cost.
- Response latency grows with mailbox size.
- Multiple concurrent requests multiply memory pressure.

### `GET /emails/{id}`

Owner-scoped single-row lookup with eager-loaded classification/override. Efficient.

### `GET /analytics` and `GET /analytics/summary`

Load all user emails, then perform several full passes (priority distribution, category distribution, volume by day, counts). Complexity **O(n × k)** with small `k`. No SQL aggregation or caching.

### `POST /accounts/{id}/sync` (real Gmail)

- One token refresh request.
- Up to `ceil(cap / page_size)` list requests (default 500/50 = 10).
- One metadata request **per unseen message**, sequentially.
- One classification per message (pure CPU).
- Database inserts per message.

For 500 new messages, this is 500 sequential Gmail HTTP calls in a single request. Latency and timeout risk are significant. There is no concurrency, batching, or background execution.

### `GET /data/export`

Loads all emails (any account status), serializes to JSON in memory, and returns the full body. Memory grows with mailbox size.

### `POST /emails/{id}/reclassify`

Pure CPU; cheap per message.

## Database characteristics

- SQLite default: single writer, limited concurrency, no network.
- `pool_pre_ping=True` adds a round trip for non-SQLite engines.
- No query-level pagination for email lists.
- Indexes exist on `email_messages.account_id`, `received_at`, `classifications.email_id`, `classification_overrides.email_id`, etc.
- `email_messages` has no compound index tuned for `(account_id, received_at)`; list queries filter by account and sort in Python.
- JSON columns (`granted_scopes`, `to_json`, `notifications`, `meta`) are portable but not indexed.

## Rate limiting

- In-process fixed-window with a lock.
- Per worker; effective limits multiply with worker count.
- Memory bounded by active keys (buckets pruned on access).
- No shared store.

## Concurrency and state

- FastAPI synchronous route handlers run in a threadpool (default) for `def` endpoints.
- SQLAlchemy sessions are per request.
- SQLite writes serialize; concurrent syncs for the same account could contend, though the unique constraint prevents duplicate messages.
- Session validation adds one query per authenticated request.

## Scaling limits by component

| Component | Limit today | Impact |
| --- | --- | --- |
| Email listing | In-memory filter/sort | Poor for large inboxes |
| Analytics | In-memory scans | Poor for large inboxes |
| Gmail sync | Sequential metadata fetches, cap 500 | Slow; no cursor for >500 |
| Rate limiting | Per process | Multi-worker bypass |
| Sessions | One DB lookup per request | Fine at moderate scale |
| Export | Full in-memory JSON | Memory risk for large mailboxes |
| SQLite | Single writer | Poor for concurrent production writes |
| No cache | Every request recomputes | Wasted CPU/DB work |

## Recommendations (not implemented)

### Near term
1. Move email filtering/sorting/pagination into SQL with proper `LIMIT/OFFSET` (or keyset pagination).
2. Add a compound index such as `(account_id, received_at)` and indexes for common filters.
3. Precompute analytics counters or cache summary results per user with invalidation on sync/override.
4. Run sync asynchronously (background job) and return a job/status handle.
5. Add Gmail `historyId` or a stored sync cursor to avoid rescanning from the newest page and to support >500-message inboxes.
6. Use a shared rate-limit store (Redis) when running multiple workers/instances.
7. Batch or parallelize Gmail metadata fetches with bounded concurrency and retry/backoff.

### Medium term
8. Add database read replicas or caching for analytics.
9. Add pagination to export or stream the JSON response.
10. Introduce observability: request latency, DB query counts, sync durations, error rates.
11. Load-test with realistic mailbox sizes (1k/10k/50k messages) and concurrent users.

## Capacity guidance (qualitative)

- **Demo / single user:** current design is fine.
- **Small pilot (tens of users, small inboxes):** likely acceptable with a single worker and SQLite/PostgreSQL.
- **Production (hundreds+ users, large inboxes):** the in-memory listing/analytics and synchronous sync will become bottlenecks first, followed by per-process rate limiting and SQLite write contention.
