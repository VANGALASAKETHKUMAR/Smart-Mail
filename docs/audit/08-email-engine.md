# 08 — Email Engine

## Overview

The email engine in `app/services/email_service.py` owns:

- Owner-scoped email retrieval.
- Filtering, sorting, and pagination.
- Effective classification resolution (override wins).
- Manual overrides, feedback, and reclassification.
- Reset of demo overrides.
- Helpers for analytics and data export.

It is deliberately provider-agnostic: demo seeds, Gmail imports, and any future provider all land in the same `email_messages` + `classifications` tables.

## Ownership scoping

Every query joins `email_messages` to `email_accounts` and filters on `EmailAccount.user_id == current_user.id`.

- List queries additionally require `EmailAccount.status == "connected"`.
- Detail queries require connected status; a disconnected account’s email returns `404`.
- Export uses `all_user_emails_any_status`, which includes disconnected accounts.
- Cross-user access returns 404, not 403, avoiding resource-existence leaks.

## Effective classification

```text
if override exists:
    category   = override.category
    priority   = override.priority
    needs_review = False
else:
    category, priority, needs_review = stored classification
```

If no classification exists (defensive fallback), the engine returns `("Other", None, False)`.

Overrides never mutate the computed `classifications` row. This preserves an auditable record of what the rules engine produced.

## Query object

`EmailQuery` supports:

| Field | Meaning |
| --- | --- |
| `search` | Case-insensitive substring across subject, from name, from address, snippet |
| `category` | Exact effective category, or `all` |
| `categories` | Tuple of allowed effective categories |
| `priority` | `RED`/`YELLOW`/`GREEN`/`N/A`/`all` |
| `review_only` | Only effective `needs_review` |
| `unread_only` | Only `is_unread` |
| `sender` | Substring of from address or from name |
| `date_from` / `date_to` | `YYYY-MM-DD` compared to the UTC received date |
| `sort` | `newest`, `oldest`, `priority`, `confidence` |
| `page` / `page_size` | Pagination |

### Semantics details

- `search` is applied after lowercasing both haystack and needle; whitespace is not normalized beyond `.strip()`.
- `sender` matches either address or display name.
- Date filtering uses the ISO date portion of `received_at`, normalized to UTC.
- `priority="N/A"` matches `priority is None` (bulk categories and any explicitly null priority).
- Unknown `sort` values fall back to `newest`.

## Sorting

| Sort | Behavior |
| --- | --- |
| `newest` | Descending `received_at` |
| `oldest` | Ascending `received_at` |
| `confidence` | Descending stored classification confidence; missing classification → 0.0 |
| `priority` | Two-pass stable sort: newest first, then bucket ascending RED→YELLOW→GREEN→N/A |

Priority sort uses the **effective** priority. Bulk categories therefore sort into the N/A bucket.

## Pagination

- `page_size` is clamped to at least 1 (route already limits 1–100).
- `total_pages = max(1, ceil(total / page_size))`.
- Requested `page` is clamped to `[1, total_pages]`.
- Response: `{items, total, page, pageSize, totalPages}`.

An empty result returns `total=0`, `page=1`, `totalPages=1`.

## Manual overrides

`update_classification`:

1. Loads the email with ownership + connected-account checks.
2. Resolves current effective category/priority.
3. Uses the provided category or keeps the current one.
4. Validates category against the 11-category list.
5. Uses the provided priority only when the field was explicitly set; otherwise keeps current.
6. Validates priority if non-null.
7. Normalizes priority: bulk categories force `None`.
8. Creates or updates the `classification_overrides` row.
9. If a verdict is supplied, also appends a `feedback` row.
10. Audits `classification.override`.
11. Returns the effective classification.

Invalid category or priority raises `ValueError`, surfaced as `422`.

## Feedback

`submit_feedback`:

- Requires `verdict` of `correct` or `incorrect` (schema-enforced).
- Creates an override if none exists, copying the current effective category/priority.
- Sets `override.verdict`.
- Appends a `feedback` row.
- Audits `classification.feedback`.

Because an override is created even when category/priority are unchanged, submitting feedback makes `isManualOverride` true and clears `needsReview` for that email.

## Reclassification

`reclassify_email`:

1. Loads the owned email.
2. Reconstructs the classifier input:
   - Demo messages: canonical fixture body, expanded relative to the message’s received date.
   - Real messages: `body=""` (bodies are not persisted).
3. Runs the rules engine.
4. Updates the stored `classifications` row in place.
5. Leaves overrides and feedback untouched.
6. Returns the effective classification (override still wins if present).
7. Audits `classification.reclassify`.

## Reset demo data

`POST /emails/reset-demo` deletes all `classification_overrides` and `feedback` rows for the user’s emails, then audits `classification.reset`. Computed classifications remain. This restores the rules-engine output as the effective result.

## Data export

`GET /data/export` builds:

```json
{
  "exportedAt": "...",
  "user": {...},
  "preferences": {...},
  "accounts": [...],
  "emails": [...]
}
```

- Emails include **all** account statuses.
- Each email includes `body: ""`.
- The response is raw JSON (`application/json`), not wrapped in the standard error/response envelope.
- Audits `data.export`.

## Data deletion

`DELETE /data`:

- Deletes all `EmailAccount` rows for the user. Cascades remove messages, classifications, overrides, feedback, and sync events.
- Resets preferences to defaults.
- Retains the user, sessions, consent records, and audit events.
- Audits `data.delete`.

This is a “delete mailbox data” operation, not full account deletion.

## Demo seeding

Demo mode (`DEMO_MODE=true`):

- `connect_gmail` creates/reconnects the demo account and calls `_seed_emails`.
- `_seed_emails` skips existing `provider_message_id`s, inserts metadata + computed classification.
- `sync_account` re-runs seeding; `added` is normally 0 after the first run.
- `SyncEvent` messages are generated from the total message count.

The fixture source is `packages/shared/fixtures/demo-emails.json`; bodies are expanded in memory for classification and never persisted.

## Known limitations

- Filtering and pagination happen **in Python after loading all user emails**, not in SQL. This is simple and correct but scales linearly with mailbox size.
- No full-text index or DB-side search.
- No body search (by design).
- No attachment content or download.
- No per-thread grouping API.
- `reset-demo` deletes feedback too; there is no “reset only overrides” option.
- Disconnected accounts disappear from the normal list/detail views but remain exportable.
