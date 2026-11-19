# 11 — Analytics

## Overview

`app/services/analytics_service.py` computes two response shapes:

- `GET /analytics/summary` → `summarize(emails)`
- `GET /analytics` → `compute(emails, corrections)`

Both operate on the user’s emails from **connected** accounts, loaded through `email_service.load_user_emails`. Effective values (override first) are used throughout.

## Dashboard summary

Response fields:

| Field | Meaning |
| --- | --- |
| `counts` | `{RED, YELLOW, GREEN}` counts of effective priority |
| `notApplicable` | Emails with `priority is None` |
| `needsReview` | Emails whose effective `needs_review` is true |
| `academic` | Emails whose effective category is `Academic` |
| `jobCareer` | Emails whose effective category is `Job/Career` |
| `total` | Total emails |
| `unread` | Unread emails |
| `categoryCounts` | Count per each of the 11 categories |
| `upcomingDeadlines` | Up to 6 future deadlines, sorted ascending |

### Deadline selection

For each email with a stored `classification.detected_deadline`:

- Parse the ISO date.
- Compute `(deadline - today).days` in UTC.
- Include only `days >= 0`.
- Sort by deadline string.
- Take the first 6.

Each entry includes `emailId`, `subject`, `from` (display name), `deadline`, `confidence`, effective `category`, and effective `priority`.

Note: deadlines come from the **stored classification**, not from an override. Overrides do not carry deadline data.

### Counting semantics

- Bulk categories have `priority=None`, so they increment `notApplicable`, never `GREEN`.
- `needsReview` is false for emails with an override (override implies manual resolution).
- `categoryCounts` includes all 11 categories with zero defaults.
- Unknown categories (defensive) increment `categoryCounts` via `.get(category, 0) + 1`, but the key set is initialized from the 11 known categories.

## Analytics

Response fields:

| Field | Meaning |
| --- | --- |
| `priorityDistribution` | Four entries: RED, YELLOW, GREEN, N/A |
| `categoryDistribution` | One entry per 11 categories |
| `volumeByDay` | Counts by UTC received date, ascending |
| `needsReview` | Effective needs-review count |
| `corrections` | Count of overrides with `verdict="incorrect"` |
| `correctionRate` | `corrections / total`, or `0.0` when total is 0 |
| `total` | Total emails |

### Priority distribution

`N/A` counts emails with effective `priority is None`. The other buckets count exact matches.

### Category distribution

Iterates the canonical 11 categories in constant order.

### Volume by day

Uses `received_at.date().isoformat()` directly (no timezone conversion at this point; values are stored as aware UTC and SQLite returns naive UTC). Days with no mail are omitted.

### Corrections

`email_service.count_corrections` counts `classification_overrides` rows with `verdict="incorrect"` for the user’s emails. This is a count of overrides, not feedback rows, so multiple feedback submissions on the same email do not inflate it beyond one override.

## Data source and scoping

- Only emails from **connected** accounts are included.
- Disconnected accounts’ mail is excluded from analytics.
- Manual overrides affect both summary and analytics.

## Frontend parity

The Python implementation mirrors `summarize` and `computeAnalytics` in `apps/web/src/lib/analytics.ts`:

- Same field names and shapes.
- Same priority/category bucket semantics.
- Same `correctionRate` behavior.
- Same upcoming-deadline cap of 6.

The demo client computes analytics from local demo emails; the backend computes from stored emails. The contract is intended to be interchangeable.

## Performance characteristics

- Loads **all** user emails into memory per request.
- Performs multiple full passes for distributions and counts.
- No SQL aggregation or caching.
- Complexity is O(n × k) with small constant `k` (categories/priorities).

This is fine for demo-sized mailboxes and a few hundred to a few thousand messages; it will not scale to large mailboxes without DB-side aggregation or precomputed counters.

## Edge cases

| Case | Behavior |
| --- | --- |
| No emails | All counts 0; `correctionRate=0.0`; `totalPages` not relevant here |
| No classification | Treated as `Other`, priority None, needs_review false |
| Override present | Effective category/priority used; needs_review false |
| Deadline in the past | Excluded from `upcomingDeadlines` |
| Invalid stored deadline | `_deadline_days` returns -1 → excluded |
| Bulk category | Priority None → `notApplicable` / N/A bucket |

## Limitations

- No time-range filters (e.g., last 7/30 days).
- No per-sender analytics.
- No trend comparison or period-over-period metrics.
- No classification-accuracy metrics beyond correction count/rate.
- No export of analytics.
- No caching; repeated dashboard calls recompute from scratch.
