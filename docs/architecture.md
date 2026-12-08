# Architecture

## Goals

- A single classification model shared by every client (web, Android, iOS).
- Privacy by default: minimal data, no mailbox modification, no unsanctioned AI.
- Clear separation between HTTP routes, business logic, persistence and external
  integrations so each layer is testable in isolation.
- Progressive delivery: the web prototype works with fictional data before any real
  integration exists.

## Layers

| Layer | Responsibility | Lives in |
| --- | --- | --- |
| Presentation (web) | Rendering, routing, forms, query state | `apps/web` |
| Presentation (mobile) | Same, native | `apps/mobile` |
| API | HTTP contracts, validation, auth, pagination | `backend/app/api` |
| Services | Business logic (auth, sync, classification, analytics) | `backend/app/services` |
| Persistence | Query helpers + ownership scoping | `backend/app/services`, `backend/app/db` |
| Models / DB | SQLAlchemy models, migrations | `backend/app/models`, `backend/app/db` |
| Integrations | Gmail client, AI adapter (replaceable) | `backend/app/services` |

## Classification pipeline

```
email metadata ──► rules engine ──► (optional) AI adapter ──► merge ──► classification
                        │                                          │
                        └── confidence, explanation, deadline, review flag
```

1. The **rules engine** produces a deterministic, explainable result (`rules-1.0.0`),
   implemented identically in TypeScript (web prototype) and Python (backend),
   verified by parity fixtures.
2. If the user has **explicitly consented** (`aiConsent`) and AI is enabled, an **AI
   adapter** may be asked for an advisory second opinion. Phase 6 ships only a local,
   deterministic **mock** provider — no external service is ever contacted and no
   provider can mutate state: output is validated against a strict Pydantic schema
   (`extra="forbid"`), never written to storage, and never applied to the mailbox.
3. A separately trained, local **ML classifier** can also return an advisory
   prediction for raw message content via `POST /emails/predict-classification`.
   Its TF-IDF features and model never leave the process; it writes no state and
   flags low-confidence or disagreeing results for manual review.
4. Results are merged with the rules engine as **authoritative**: on disagreement the
   rules result wins, `recommended` follows the rules, and the message is flagged
   `needsReview`.

Priority for bulk categories (`Promotions`, `Newsletters`, `Spam`,
`Suspected Phishing`) is stored as `null` — meaning *not applicable* to priority
totals, not "green".

## Phase 2 (web prototype) approach

During the prototype, the classification engine is implemented in TypeScript under
`apps/web/src/lib` so the UI can be exercised against the fictional dataset without
a backend. The same rules are re-implemented in Python (`Phase 4`) and the
TypeScript copy becomes test fixtures for parity checks. Keeping the rule set small
and pure makes that duplication deliberate and verifiable rather than accidental.

A single shared dataset powers both stacks: `apps/web/src/lib/demo-data.ts` is the
canonical 57-email source, exported to `packages/shared/fixtures/demo-emails.json`,
and the backend seeds from that JSON. A `classification-golden.json` fixture locks
the engine output so TypeScript and Python cannot drift.

## Security hardening (Batch 2)

- **Server-side sessions**: JWTs carry a `jti` claim referencing `user_sessions`
  (`app/models/engagement.py`, `app/services/session_service.py`). Every
  token-issuing auth route creates a session row; `get_current_user` rejects
  missing/revoked/expired sessions, so logout and password change invalidate
  tokens immediately. Sessions are listable and individually revocable.
- **Auth rate limits**: dependency-free in-process fixed-window limiter
  (`app/core/ratelimit.py`) on register/login/demo/reset/AI/sync with a
  consistent `429` + `Retry-After`. Per-process by design — distributed counters
  only when a deployment justifies them.
- **Password policy + reset**: min 10 / three-of-four character classes enforced
  in `app/core/password_policy.py` (register + reset confirm); single-use
  expiring reset nonces (SHA-256 hash stored, `devResetToken` in dev/test only).
- **Token lifecycle**: versioned Fernet ciphertext (`k<fingerprint>:…`) with a
  decryption-only retired-key ring (`TOKEN_ENCRYPTION_KEYS`) and legacy fallback;
  rotated refresh tokens persisted on sync; provider-side revocation on disconnect
  (best-effort). See `docs/security-and-privacy.md`.
- **Production guard**: `_production_safety` validation in `app/core/config.py`
  refuses non-dev boots with insecure defaults.

## Phases 3–6 (implemented)

- **Phase 3 — backend foundation**: FastAPI + SQLite (PostgreSQL-ready persistence).
  Auth (Argon2id + JWT), mailbox accounts, email metadata, classification rows with
  separate user overrides and feedback, preferences/consent, audit + sync events,
  export/delete. The web app switches between its in-browser demo API and the
  backend via `VITE_API_MODE`; both satisfy the same `DemoApi` interface.
- **Phase 4 — rules engine + parity**: Python port under `app/services/classification.py`
  with TS↔Python parity tests, shared golden fixture, seed-from-JSON demo data, and a
  `reclassify` endpoint that recomputes a message while preserving manual overrides.
- **Phase 5 — real Gmail (read-only)**: OAuth consent flow (`GET`-style endpoints
  under `/accounts/gmail/`), state signed with a short-lived JWT, refresh tokens
  encrypted at rest (Fernet), httpx-based Google client fetching **metadata only**
  (`format=metadata`, never bodies). Identity is resolved from the Gmail
  `users/me/profile` endpoint using the read-only token (single `gmail.readonly`
  scope, no OpenID scopes). The browser callback lands on the web app
  (`/oauth/gmail/callback`), which forwards `code` + state to the backend JSON
  endpoint for a server-side exchange. Inbox sync pages through `nextPageToken`
  bounded by a configurable cap and reports `partial` honestly when capped; sync
  is idempotent and classifies via the rules engine.
- **Phase 6 — AI adapter**: replaceable provider package (`app/services/ai/`) off by
  default (`AI_ENABLED=false`), mock provider reusing the rules engine, server-side
  consent gating, strict output validation, explicit single-message analysis.

Still deferred: mobile apps (`Phase 7`) and deployment (`Phase 8`).

## Deferred decisions (deliberately uncommitted)

- AI provider (privacy, cost, quality review pending).
- Hosting provider and paid budget.
- Background worker / Redis (only if justified later).
- Dark theme.
