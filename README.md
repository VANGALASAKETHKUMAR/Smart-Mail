# SmartMail AI

SmartMail AI is a privacy-first, AI-ready email management app for students and job
seekers. It helps you spot the emails that matter — academic deadlines, interview
invitations, recruiter messages, finance alerts — and understand *why* each email
was prioritized.

> Status: **active development**. The web prototype and backend are being built in
> verifiable milestones. Gmail OAuth, external AI, mobile apps and deployment are
> tracked as separate, later phases and are **not** activated yet.

## What it does

Every eligible email receives **two** independent classifications:

1. **Priority** — `RED` (high), `YELLOW` (medium), `GREEN` (normal), or *not
   applicable* for bulk categories.
2. **Category** — one of: Personal, Work, Academic, Job/Career, Finance/Billing,
   Promotions, Newsletters, Notifications, Spam, Suspected Phishing, Other.

Promotions, newsletters, spam and suspected phishing are excluded from normal
priority totals rather than being counted as "green".

Each classification carries a confidence score, a plain-English explanation, a
suggested next action, an optional detected deadline, the classifier version, and a
review-required flag. Never invents facts: ambiguous signals are flagged for review.

## Architecture (high level)

```mermaid
flowchart LR
    U[User] --> W[Web app<br/>React + Vite + TS]
    U --> M[Mobile app<br/>React Native + Expo]
    W -->|/api/v1 JSON| B[Backend<br/>FastAPI]
    M -->|/api/v1 JSON| B
    B --> DB[(PostgreSQL)]
    B -.read-only.-> G[Gmail API]
    B -.replaceable adapter.-> AI[AI provider<br/>deferred]
```

- **Web** (`apps/web`): React, Vite, TypeScript strict, Tailwind CSS, React Router,
  TanStack Query, React Hook Form + Zod, Recharts, Lucide icons. Runs against either
  the in-browser demo API or the FastAPI backend.
- **Backend** (`backend`): Python, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic,
  SQLite (dev) / PostgreSQL (prod), Argon2id password hashing, JWT sessions,
  Pytest + HTTPX.
- **Mobile** (`apps/mobile`): React Native, Expo, TypeScript, Expo Router (later phase).
- **Shared types** (`packages/shared-types`): API contracts shared across clients.

## Repository layout

```
smart-mail/
  apps/
    web/            # React + Vite web app
    mobile/         # Expo React Native apps (later phase)
  backend/          # FastAPI service (auth, mail API, analytics)
    app/            # application package
      api/routes/   # HTTP routes
      models/       # SQLAlchemy models
      schemas/      # Pydantic contracts
      services/     # business logic
    migrations/     # Alembic migrations
    tests/          # Pytest suite
  packages/
    shared-types/   # shared TypeScript types
  docs/             # architecture, security, rules, guides
  scripts/          # developer helper scripts
  README.md
```

## Documentation

- `docs/architecture.md` — system design
- `docs/classification-rules.md` — the deterministic rules and test cases
- `docs/security-and-privacy.md` — threat model and privacy decisions
- `docs/development-guide.md` — local setup, Windows-first
- `docs/api.md` — REST API reference
- `docs/database.md` — data model / migrations

## Quick start

### Web prototype (demo mode, no backend)

```powershell
cd apps/web
npm install
npm run dev
```

Open http://localhost:5173. By default the app runs entirely on **fictional demo
data** in the browser — no accounts, no credentials, no external AI.

### Full stack (web + backend)

```powershell
# 1. Backend
cd backend
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# 2. Web (new terminal), pointed at the backend
cd apps/web
Copy-Item .env.example .env.local
# set VITE_API_MODE=backend in .env.local
npm install
npm run dev
```

Backend docs: http://localhost:8000/docs. The backend defaults to SQLite; set
`DATABASE_URL` to a `postgresql+psycopg://...` URL for PostgreSQL (see
`docs/database.md`).


## Principles

- No automatic mailbox modification (no send/reply/delete/move/label changes).
- No full email bodies persisted by default.
- Never commit secrets or real email content.
- External AI providers stay unselected until reviewed and approved.
