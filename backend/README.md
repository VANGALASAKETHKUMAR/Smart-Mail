# SmartMail AI — backend

FastAPI service providing authentication, the mailbox/email API, classification
overrides, feedback, dashboard analytics and data-control endpoints.

- Stack: FastAPI · Pydantic v2 · SQLAlchemy 2 · Alembic · Argon2id · JWT · Pytest
- Default DB: SQLite (zero-config). Production: PostgreSQL (see `docs/database.md`)
- API reference: [`docs/api.md`](../docs/api.md) · Interactive: `/docs`

## Quick start (Windows / PowerShell)

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Health check: <http://localhost:8000/api/v1/health>

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Tests use a throwaway SQLite database and never touch real data. They cover
auth, per-user isolation, accounts/seeding, filters/pagination, classification
overrides/feedback, preferences, data export/delete and analytics totals.

## Demo mode

`DEMO_MODE=true` (default) means `POST /accounts/gmail/connect` and
`POST /accounts/{id}/sync` seed the **fictional** dataset in
`app/services/demo_data.py` instead of calling Google. With a real OAuth client
configured, Phase 5 will upsert the account from the OAuth callback instead.

## Advisory ML classifier

A local TF-IDF + logistic-regression model can provide a second opinion on
category and priority. It **never replaces the rules engine**, never writes to
storage, and is only exposed through `POST /api/v1/emails/predict-classification`.
No email content leaves the process, and the endpoint does not require AI
consent.

Train the model from the backend directory:

```powershell
.\.venv\Scripts\python.exe scripts\train_mail_classifier.py
```

Training uses synthetic examples generated from the documented rules plus the
shared fixture emails. Use `--include-overrides` to add manual UI corrections
from the configured database, and `--database-url` to read a different one:

```powershell
.\.venv\Scripts\python.exe scripts\train_mail_classifier.py --include-overrides
```

The artifact is written to `models/mail_classifier.joblib` (ignored by git) and
metrics to `models/mail_classifier.metrics.json`. The holdout and fixture
accuracy are printed after training. Use `ML_MODEL_PATH` to store it elsewhere
and `ML_REVIEW_THRESHOLD` to control the advisory review flag.

## Configuration

All settings come from environment variables / `.env` (see `.env.example`):
`DATABASE_URL`, `SECRET_KEY` (≥ 32 bytes), `ACCESS_TOKEN_EXPIRE_MINUTES`,
`CORS_ORIGINS`, `DEMO_MODE`, `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` /
`GOOGLE_REDIRECT_URI`, `ML_MODEL_PATH`, `ML_REVIEW_THRESHOLD` (0–1). Never
commit a real `.env`.

## Layout

```
backend/
  app/
    api/            # deps.py, router.py, routes/*.py
    core/           # config, security, constants, logging
    db/             # base.py, session.py
    models/         # SQLAlchemy models
    schemas/        # Pydantic request/response models (camelCase JSON)
    services/       # auth, accounts, emails, analytics, ML classifier, demo data, serializers
    main.py         # FastAPI app
  migrations/       # Alembic
  models/           # Trained classifier artifact (gitignored)
  scripts/          # Training entry point
  tests/            # Pytest
```

## Safety

- Passwords hashed with Argon2id; JWT bearer sessions (HS256).
- Email **bodies are never stored**; exports/list responses omit them.
- Every mail query is scoped to the authenticated owner (404 on others' data).
- Google OAuth is intentionally stubbed (501) until Phase 5 credentials exist.
