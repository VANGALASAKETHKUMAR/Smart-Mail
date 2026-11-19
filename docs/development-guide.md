# Development guide (Windows-first)

## Prerequisites

| Tool | Version used | Check |
| --- | --- | --- |
| Node.js | 24.x (20+ required) | `node --version` |
| npm | 11.x | `npm --version` |
| Python | 3.13 | `py --version` (use `py`, not `python`) |
| Git | 2.5x | `git --version` |

Docker is optional and not required for the web prototype or the backend's SQLite
default. It is only needed if you prefer PostgreSQL via `docker compose`.

## Web app

```powershell
cd apps/web
npm install
npm run dev      # dev server on http://localhost:5173
npm run build    # type-check + production build
npm test         # unit tests (Vitest)
```

To talk to the backend instead of the in-browser demo, create `apps/web/.env.local`
from `.env.example` and set `VITE_API_MODE=backend`.

## Backend

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env    # fill in placeholders locally
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
.\.venv\Scripts\python.exe -m pytest   # run the test suite
```

If PowerShell blocks activation scripts, either run once:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` — or skip activation and call
`.\.venv\Scripts\python.exe` directly (as above).

## Security hardening notes

- **Sessions** (`user_sessions` table + JWT `jti` claim): every login/register/demo
  creates a server-side session; logout revokes it, password reset revokes all of
  them. Tokens issued before upgrading to this build lack a `jti` and are rejected,
  so clients simply re-login after `alembic upgrade head` runs the new migration.
- **Passwords**: 10–200 characters with at least three of uppercase/lowercase/
  number/symbol, enforced on register and password reset. Existing dev accounts
  with weaker passwords should be re-registered.
- **Rate limits**: enforced in-process (per worker). `RATE_LIMIT_ENABLED=false`
  disables them for the local demo. See the intro comment in
  `app/core/ratelimit.py` for the proxy/multi-worker caveats.
- **Password reset tokens**: single-use nonces (SHA-256 hash stored) returned
  inline as `devResetToken` only in `development`/`test`. Production sends them
  out-of-band (no mail provider is wired up yet).
- **Refresh tokens**: stored Fernet-encrypted with a key-fingerprint header
  (`k<fp>:…`). Rotate `TOKEN_ENCRYPTION_KEY` and keep the old key in
  `TOKEN_ENCRYPTION_KEYS` for decryption; legacy plain tokens stay readable.

## Troubleshooting

- **`python` opens the Microsoft Store** — use the `py` launcher instead, or disable
  the App Execution Alias for Python.
- **Port already in use** — `npm run dev -- --port 5174`.
- **Build type errors** — run `npm run typecheck` for the full list.
