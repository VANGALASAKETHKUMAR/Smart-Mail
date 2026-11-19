# 09 — Classification Engine

## Overview

`app/services/classification.py` implements a **pure, deterministic, side-effect-free** rules engine. It performs no I/O, no network calls, and no global mutation. It is a Python port of `apps/web/src/lib/rules.ts` and is intended to produce identical results for the same input.

- Version: `rules-1.0.0`
- Review threshold: `0.55`
- Categories: 11
- Priorities: `RED`, `YELLOW`, `GREEN`, or `None` (not applicable)
- Bulk categories always have `priority=None`: Promotions, Newsletters, Spam, Suspected Phishing.

## Inputs

`RuleInput`:

| Field | Meaning |
| --- | --- |
| `from_name` | Sender display name |
| `from_address` | Sender address |
| `subject` | Subject line |
| `snippet` | Short preview |
| `body` | Optional body (demo/reclassify only; real Gmail sync passes `""`) |
| `received_at` | ISO timestamp used as the deadline base |
| `to` | Tuple of recipients (unused by current rules) |
| `has_attachments` | Boolean (available but not currently used in scoring) |

The normalized haystack is `subject + snippet + body`, lowercased and whitespace-collapsed.

## Output

`ClassificationResult`:

| Field | Meaning |
| --- | --- |
| `category` | One of 11 categories |
| `priority` | `RED`/`YELLOW`/`GREEN`/`None` |
| `confidence` | Heuristic signal-agreement score in `[0,1]`, rounded to 2 decimals |
| `explanation` | Human-readable evidence |
| `suggested_action` | Action guidance |
| `detected_deadline` | ISO date or `None` |
| `needs_review` | True when ambiguous or below threshold |
| `classifier_version` | `rules-1.0.0` |
| `classified_at` | Timestamp supplied by the caller |

**Confidence is not a calibrated probability.** It is a heuristic score.

## Evaluation precedence

The first matching detector wins:

```text
1. Phishing        (score-based, threshold 0.45)
2. Spam            (≥2 spam terms)
3. Academic        (domain-aware)
4. Job/Career
5. Newsletters
6. Finance/Billing
7. Promotions
8. Work
9. Notifications
10. Personal
11. Other          (fallback, GREEN, needs_review=True)
```

This order is significant: a message that looks like phishing is never reclassified as finance, even if it mentions invoices.

## Phishing detection

Signals combine domain reputation and content:

**Domain score**

- Impersonated brand or brand sent from a free-mail domain: `+0.45`
- Suspicious TLD (`.info`, `.xyz`, `.top`, `.ru`, `.tk`, `.gq`, `.cf`, `.ml`, `.buzz`, `.click`, `.link`, `.country`): `+0.2`
- Lookalike domain (brand name inside domain, or `secure/verify/account/login/update/support/billing` followed by `-`/`.`): `+0.2`

**Content score**

- ≥1 credential-request phrase: `+0.3`
- ≥2 credential-request phrases: additional `+0.15`
- Urgency term plus credential term: `+0.15`
- Payment-request term: `+0.3`
- Generic greeting (`Dear customer/user/...`): `+0.1`

**Decision**

- Total `< 0.45` → not phishing.
- `≥ 0.45` → `Suspected Phishing`.
- `≥ 0.65` → confidence `0.6 + score * 0.35` (capped 0.92), `needs_review=False`.
- `0.45–0.65` → confidence `0.5`, `needs_review=True`.
- Priority is always `None`.

The brand list includes PayPal, Google/Gmail, Microsoft/Outlook, Apple/iCloud, Amazon, Netflix, Instagram, Facebook, WhatsApp, LinkedIn, Steam, SBI, HDFC, ICICI, and Axis. First brand match wins.

## Spam

- Requires ≥2 spam terms (prize/lottery/loan/risk-free/etc.).
- Category `Spam`, priority `None`.
- Confidence `0.65 + min(matches, 3) * 0.08`, capped 0.9.
- `needs_review=False`.

## Academic

- Domain is academic if it contains `.edu`, `.ac.`, `.university`, `.college`, `university.`, or `college.`.
- Requires ≥1 academic term for an academic domain, or ≥2 otherwise.
- Deadline parsed from `subject + body`.
- Priority from deadline: ≤3 days → RED, ≤7 → YELLOW, otherwise GREEN.
- Confidence `0.6 + (0.15 if academic domain) + min(matches,3)*0.05 + (0.05 if deadline)`.
- `needs_review=True` only when the deadline is ambiguous.

## Job/Career

- Requires at least one job term.
- Sub-classification:
  - Rejection language → GREEN.
  - Offer letter → RED.
  - Interview with a date → RED if 0–7 days, else YELLOW.
  - Interview without a date → YELLOW.
  - Recruiter outreach → YELLOW.
  - Other application status → GREEN.
- Confidence `0.6 + (0.15 if deadline) + min(matches,3)*0.06`.
- `needs_review` only for ambiguous deadlines.

## Newsletters

- Matches newsletter/digest terms, or an unsubscribe link from a non-free-mail domain with fewer than 2 promotional signals.
- Category `Newsletters`, priority `None`.
- Confidence 0.85 for explicit newsletter terms, 0.65 for bulk/unsubscribe inference.

## Finance/Billing

- Requires ≥2 finance terms, or a bank/statement/invoice-like domain or haystack.
- Priority:
  - Declined/failed payment → RED.
  - Action required / payment due / overdue / failed → deadline-based (≤3 RED, ≤7 YELLOW, else YELLOW).
  - Otherwise deadline-based with GREEN fallback.
- Confidence `0.6 + min(matches,3)*0.06 + (0.1 if deadline) + (0.1 if action required)`.

## Promotions

- Requires ≥2 promotional terms.
- Category `Promotions`, priority `None`.
- Confidence `0.6 + min(matches,3)*0.08`, capped 0.9.

## Work

- Requires ≥2 work terms.
- Priority YELLOW if deadline/asap/today/tomorrow language, else GREEN.
- Confidence `0.55 + min(matches,3)*0.07`, capped 0.85.

## Notifications

- Matches automated sender local-part (no-reply, notifications, alerts, billing, etc.) or ≥1 transactional term.
- Priority YELLOW if action-required language (`action required|failed|declined|suspended|verify`), else GREEN.
- Confidence `0.6 + (0.15 if transactional) + (0.1 if automated)`.

## Personal

- Only for free-mail domains.
- GREEN; confidence 0.75 if conversational language, else 0.6.
- `needs_review` true when not conversational.

## Fallback

- Category `Other`, priority GREEN, confidence 0.35, `needs_review=True`.

## Deadline detection

`detect_deadline` checks, in order:

1. **Ambiguous phrases** (`end of the month`, `next week`, `soon`, `asap`, etc.) → returns `iso=None`, `ambiguous=True`. No fabricated date.
2. ISO date `YYYY-MM-DD`.
3. `DD/MM/YYYY` or `DD-MM-YYYY`.
4. `DD Mon [YYYY]` (month-name forms).
5. `Mon DD [YYYY]`.
6. Relative `in/within N hours|days|weeks` (hours rounded up to days).
7. `tomorrow`.
8. `today`.

Month-name forms default to the year of `received_at`. Invalid day/month values are ignored.

## Finalization

- Bulk categories force `priority=None`.
- `needs_review = detector_flag or confidence < 0.55`.
- Confidence is rounded using a JavaScript-compatible half-up rule and clamped to `[0,1]`.
- `classifier_version` is always `rules-1.0.0`.

## Parity

- The Python engine is compared against shared fixtures in `packages/shared/fixtures/` by `backend/tests/test_parity.py`.
- A deliberate JS quirk is reproduced: `_local_part_of` drops the final character when `@` is missing, mirroring `address.slice(0, -1)` behavior.
- `test_classification.py` and `test_parity.py` cover rules and fixture agreement.

## Strengths

- Deterministic and auditable.
- No network dependency.
- Explainable output with evidence.
- Conservative about ambiguous deadlines.
- Strong bulk-category handling.

## Limitations

- Keyword/rule-based, so it can be gamed and will miss novel phrasing.
- English-centric.
- Sender reputation is static (brand list + TLD list), not learned.
- `has_attachments` and recipient list are not used.
- Confidence is heuristic, not calibrated.
- Real Gmail sync cannot use full bodies, so classification quality depends on subject + snippet.
