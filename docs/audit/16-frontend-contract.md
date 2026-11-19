# 16 — Frontend / Backend Contract

## Mode selection

`apps/web/src/lib/api.ts` selects the implementation at build/run time:

```ts
const mode = import.meta.env.VITE_API_MODE ?? 'demo'
export const api: DemoApi = mode === 'backend' ? backendApi : demoApi
```

| Mode | Behavior |
| --- | --- |
| `demo` (default) | In-browser `localStorage` data; no backend required |
| `backend` | Calls the FastAPI service |

Environment (`.env.example`):

```text
VITE_API_MODE=demo
VITE_API_BASE_URL=http://localhost:8000/api/v1
```

## Transport

`apps/web/src/lib/http.ts`:

- Base URL defaults to `http://localhost:8000/api/v1`, trailing slashes removed.
- Bearer token stored in `localStorage` under `smartmail.backend.token`.
- JSON content type set automatically for bodies.
- 204 responses return `undefined`.
- 401 responses clear the stored token.
- 429 returns a friendly rate-limit message.
- Error parsing reads `detail` (string or first validation `msg`).

## Interface parity

`backendApi` is typed as `DemoApi` (`apps/web/src/lib/backend-api.ts`), so the backend implementation must satisfy the same interface as the demo implementation. Most methods are thin pass-throughs because the backend already emits camelCase JSON.

## Endpoint mapping

| Client method | Backend route |
| --- | --- |
| `getSession` | `GET /auth/me` (returns null on 401) |
| `login` | `POST /auth/login` |
| `register` | `POST /auth/register` |
| `loginWithGoogle` | `POST /auth/demo` |
| `logout` | `POST /auth/logout` |
| `listEmails` | `GET /emails?...` |
| `getEmail` | `GET /emails/{id}` (null on 404) |
| `listEmailsForCategory` | `GET /emails?...&categories=a,b` |
| `updateClassification` | `PATCH /emails/{id}/classification` |
| `submitFeedback` | `POST /emails/{id}/feedback` |
| `reclassifyEmail` | `POST /emails/{id}/reclassify` |
| `resetDemoData` | `POST /emails/reset-demo` |
| `getSummary` | `GET /analytics/summary` |
| `getAnalytics` | `GET /analytics` |
| `getPreferences` | `GET /preferences` |
| `updatePreferences` | `PATCH /preferences` |
| `getAiStatus` | `GET /ai/status` |
| `analyzeEmailWithAi` | `POST /emails/{id}/ai/analyze` |
| `listAccounts` | `GET /accounts` |
| `connectGmail` | `POST /accounts/gmail/connect` (demo path) |
| `getGmailAuthUrl` | `POST /accounts/gmail/auth-url` |
| `completeGmailOAuth` | `POST /accounts/gmail/callback` |
| `disconnectGmail` | `DELETE /accounts/{id}` |
| `syncAccount` | `POST /accounts/{id}/sync` |
| `getSyncEvents` | `GET /accounts/sync-events` |
| `exportData` | `GET /data/export` (text) |
| `deleteAllData` | `DELETE /data` |

## Query parameter mapping

`emailParams` sends camelCase query keys matching the FastAPI route:

- `search`, `category`, `priority`, `reviewOnly`, `unreadOnly`, `sender`, `dateFrom`, `dateTo`, `sort`, `page`, `pageSize`, `categories`.

This matches `routes/emails.py`.

## Gmail connection behavior

`useConnectGmail` (`apps/web/src/hooks/queries.ts`) branches on `apiMode`:

- **Demo mode:** calls `api.connectGmail()` → immediate demo account.
- **Backend mode:** calls `api.getGmailAuthUrl()` and redirects to Google.

Consequence: **backend mode always uses the real OAuth path**, even if the backend is running with `DEMO_MODE=true` and no Google credentials. In that configuration, `POST /accounts/gmail/auth-url` returns `400 "Gmail is not configured"`, so the UI cannot use the backend’s demo seeding. The backend demo mailbox is reachable only through the frontend demo mode or by calling `POST /accounts/gmail/connect` directly.

The OAuth callback page (`apps/web/src/pages/OAuthCallback.tsx`):

- Reads `code` and `state` from the query string.
- Immediately strips them from the URL via `history.replaceState`.
- Calls `api.completeGmailOAuth(code, state)`.
- Redirects to `/app/settings` on success.
- Displays an error card on failure.

## Settings page

`apps/web/src/pages/Settings.tsx` uses:

- `useSession`, `useAccounts`, `usePreferences`, `useSyncEvents`
- `useUpdatePreferences`, `useConnectGmail`, `useDisconnectGmail`, `useSyncAccount`, `useResetDemo`
- `api.exportData()` and `api.deleteAllData()`

It covers profile display, account connect/disconnect/sync, preferences, sync events, data export, data deletion, and demo reset.

## Contract mismatches and gaps

| Item | Observation | Impact |
| --- | --- | --- |
| `loginWithGoogle` | Backend maps it to `/auth/demo`, not a real Google sign-in | UI “Google” login is a demo login |
| Demo login validation | Demo client requires password ≥ 6; backend login accepts any non-empty string then checks credentials | Different UX before a real auth attempt |
| Gmail connect in backend+demo mode | UI always requests an OAuth URL; backend demo mode has no Google credentials | “Connect Gmail” fails in that configuration |
| Password reset | Backend supports request/confirm; no corresponding client method in `DemoApi` | Not exposed by the audited UI contract |
| Session management | Backend supports list/revoke; no `DemoApi` methods | Not exposed by the audited UI contract |
| Email verification | Not implemented anywhere | — |
| Notifications | Backend stores preferences; no delivery | Preferences are cosmetic |
| `body` | Backend always returns `""` | UI cannot show full content (by design) |
| Export format | Backend returns raw JSON text; client downloads it | Contract matches |
| Error envelope | Backend uses `{error, detail}`; client only reads `detail` | Fine; `error` is ignored |

## Type alignment

- Backend `AccountOut` → `GmailAccount` fields (`id`, `provider`, `address`, `status`, `grantedScopes`, `lastSyncedAt`, `createdAt`).
- Backend `ClassificationOut` → `Classification` (`priority`, `category`, `confidence`, `explanation`, `suggestedAction`, `detectedDeadline`, `needsReview`, `classifierVersion`, `classifiedAt`, `isManualOverride`, `feedbackVerdict`).
- Backend `Paginated` → client `Paginated<T>` (`items`, `total`, `page`, `pageSize`, `totalPages`).
- Backend `DashboardSummaryOut` → client `DashboardSummary`.
- Backend `AnalyticsOut` → client `AnalyticsResult`.
- Backend `PreferencesOut` → client `Preferences`.

## Verification status

The contract was verified by reading the client and server source. No end-to-end browser test was run during this audit. Frontend tests were not executed.
