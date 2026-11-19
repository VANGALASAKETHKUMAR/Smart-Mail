# Classification rules

Two independent outputs per email: **priority** and **category**.

## Priority

| Value | Meaning | Applies to |
| --- | --- | --- |
| `RED` | High — needs attention soon | action/decision categories |
| `YELLOW` | Medium | action/decision categories |
| `GREEN` | Normal | action/decision categories |
| `null` | Not applicable | Promotions, Newsletters, Spam, Suspected Phishing |

`null` is **not** green. Bulk categories are excluded from priority totals entirely.

Priority-bearing categories: Personal, Work, Academic, Job/Career,
Finance/Billing, Notifications, Other.

## Category

`Personal`, `Work`, `Academic`, `Job/Career`, `Finance/Billing`, `Promotions`,
`Newsletters`, `Notifications`, `Spam`, `Suspected Phishing`, `Other`.

## Signals used

Rules consider sender domain, sender reputation hints, subject, and — when
available — body text. **A single keyword never decides the outcome.** Signals are
combined into evidence; contradictory evidence lowers confidence.

### Worked example rules

1. **Interview invitation** — `Job/Career`. If a concrete interview date/time is
   detected → `RED`; if the invite asks to schedule but gives no date → `YELLOW`.
2. **Academic submission deadline** — `Academic`. Deadline within 72h → `RED`;
   within 7 days → `YELLOW`; otherwise `GREEN`. Reminder-for-a-known-date is
   *not* a new deadline.
3. **Bank statement** — `Finance/Billing` `GREEN` unless an explicit due date or
   "action required" is present → then `YELLOW`/`RED`.
4. **Newsletter containing "urgent"** — stays `Newsletters` (priority `null`);
   the word alone is not evidence of priority.
5. **Unknown recruiter** — `Job/Career`, never `Spam` on the basis of being unknown.
6. **Promo pretending to be a security alert** — evaluated for phishing signals
   (lookalike domain, urgency + credential request, mismatched links, generic
   greeting + threat). Strong signals → `Suspected Phishing`; partial → `review`.
7. **Urgent keywords only** — never sufficient for `RED`.
8. **Ambiguous** — low confidence → `needs_review = true`, priority `null` if unsure.

## Confidence & review

- Confidence is a 0–1 score derived from signal strength and agreement.
- Below `REVIEW_THRESHOLD` (0.55) → `needs_review = true`.
- Detected deadlines are only recorded when an explicit, parseable date exists.
  Ambiguous phrases ("end of month") are **left unresolved** and flagged for review.
- Never invent deadlines, senders, or facts.

## Output shape

```ts
interface Classification {
  priority: 'RED' | 'YELLOW' | 'GREEN' | null
  category: Category
  confidence: number          // 0..1
  explanation: string         // plain English, cites the evidence
  suggestedAction: string
  detectedDeadline: string | null  // ISO date if explicit
  needsReview: boolean
  classifierVersion: string
  classifiedAt: string        // ISO timestamp
}
```

## Labelled test set

`apps/web/src/lib/demo-data.ts` ships ≥50 fictional emails, each with an
`expected` classification block. `apps/web/src/lib/rules.test.ts` asserts the
engine reproduces those expectations (allowing review cases to differ by design).
