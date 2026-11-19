# 07 — Gmail Integration

## Scope and guarantees

- **Read-only.** Only `https://www.googleapis.com/auth/gmail.readonly` is requested.
- **Metadata only.** Sync requests `format=metadata`; full bodies are never fetched or stored.
- **No mailbox mutation.** There are no send, reply, forward, delete, archive, label, or modify calls anywhere in the codebase.
- **Bounded.** Each sync pages at most `GMAIL_SYNC_CAP` (default 500) message IDs.
- **Idempotent.** Messages are deduplicated by `(account_id, provider_message_id)`.
- **Honest about partial results.** A capped sync reports `status="partial"`.

## Components

| File | Role |
| --- | --- |
| `app/services/google_oauth.py` | Consent URL, signed state, code exchange, refresh, revoke, profile lookup |
| `app/services/gmail_client.py` | Read-only Gmail REST client |
| `app/services/import_service.py` | Import unseen messages and classify |
| `app/services/account_service.py` | Connect, complete OAuth, sync, disconnect |
| `app/services/token_encryption.py` | Encrypt refresh tokens at rest |
| `app/api/routes/accounts.py` | HTTP endpoints |
| `app/core/config.py` | Google credentials, redirect URI, scope, sync bounds |

## Configuration

| Setting | Default | Purpose |
| --- | --- | --- |
| `GOOGLE_CLIENT_ID` | empty | OAuth client |
| `GOOGLE_CLIENT_SECRET` | empty | OAuth client |
| `GOOGLE_REDIRECT_URI` | `http://localhost:5173/oauth/gmail/callback` | Must match Google console |
| `GMAIL_READONLY_SCOPE` | `.../auth/gmail.readonly` | Fixed read-only scope |
| `GMAIL_SYNC_PAGE_SIZE` | 50 | `messages.list` page size |
| `GMAIL_SYNC_CAP` | 500 | Max message IDs per sync |
| `TOKEN_ENCRYPTION_KEY` | empty | Fernet key; required outside development |
| `TOKEN_ENCRYPTION_KEYS` | empty | Retired keys for decryption during rotation |

## OAuth flow

```text
Client
  │ POST /accounts/gmail/auth-url
  ▼
Backend signs state JWT (sub=user.id, aud="smartmail-gmail-oauth", TTL 10 min)
  │ returns authorizationUrl
  ▼
Browser → Google consent (gmail.readonly, access_type=offline, prompt=consent)
  │ redirects to GOOGLE_REDIRECT_URI with ?code&state
  ▼
Web callback page → POST /accounts/gmail/callback { code, state }
  │ verify state signature/audience/expiry and sub == current user
  │ POST https://oauth2.googleapis.com/token (authorization_code)
  │ GET  Gmail users/me/profile → emailAddress
  │ encrypt refresh_token → k<version>:<fernet>
  │ upsert email_accounts row
  ▼
AccountOut
```

### Why the Gmail profile endpoint

Identity is resolved from `https://gmail.googleapis.com/gmail/v1/users/me/profile` using the same access token. This avoids requesting `openid` or `email` scopes, keeping the consent screen to the narrowest useful permission.

### State protection

- Signed with the application `SECRET_KEY` using HS256.
- Audience: `smartmail-gmail-oauth`.
- TTL: 10 minutes.
- Subject must equal the authenticated user’s id; otherwise `400 "Invalid or expired OAuth state"`.

## Refresh-token encryption

`app/services/token_encryption.py`:

- Active key: `TOKEN_ENCRYPTION_KEY`; in development it falls back to a SHA-256-derived key from `SECRET_KEY`.
- Fernet (AES-128-CBC + HMAC) wraps the token.
- Stored format: `k{8-char-fingerprint}:{fernet-ciphertext}`.
- Key ring: active key first, then `TOKEN_ENCRYPTION_KEYS` for decryption only.
- Legacy ciphertext without the `k...:` header is tried against every trusted key.
- Decryption failure returns `None`; callers treat this as “reconnect needed” rather than silently proceeding.

## Sync algorithm (real Gmail)

```text
POST /accounts/{id}/sync
  → account must be status="connected"
  → decrypt refresh token (fail → 409 "reconnect")
  → refresh access token
      (if Google returns a rotated refresh_token, re-encrypt and store it)
  → GmailClient.list_message_ids(page_size, cap)
      GET /messages?maxResults=...&q=in:inbox[&pageToken=...]
      follow nextPageToken until exhausted or cap reached
      detect non-advancing page tokens
  → for each unseen id:
      GET /messages/{id}?format=metadata
          &metadataHeaders=From&metadataHeaders=To
          &metadataHeaders=Subject&metadataHeaders=Date
      store metadata row
      classify with rules engine (body="")
  → update last_synced_at
  → write SyncEvent (success/partial) and audit event
  → return { added, status, message }
```

### Data extracted per message

- `provider_message_id`, `thread_id`
- `from_name`, `from_address`
- `to` list
- `subject`
- `snippet`
- `received_at` (parsed from the `Date` header, UTC; falls back to now)
- `is_unread` (`UNREAD` in `labelIds`)
- `has_attachments` (payload filename or nested parts)

No body, attachments, or raw MIME content is stored.

### Error handling

| Condition | Behavior |
| --- | --- |
| 401 from Gmail | `GmailAccessError("Access token rejected")` → sync 409 |
| 429 from Gmail | `GmailAccessError("rate limit hit")` → sync 409 |
| Other ≥400 | `GmailAccessError("Gmail API error: HTTP n")` → sync 409 |
| Non-advancing page token | `GmailAccessError` → sync 409 |
| Refresh token cannot decrypt | 409 “reconnect the account” |
| OAuth refresh failure | 409 “Gmail sync failed: …” |

Errors are converted to `ValueError` in `account_service.sync_account` and surfaced as `409` by the route.

### Cap behavior and limitation

`list_message_ids` returns `(ids, complete)` where `complete=False` when the cap stops pagination. The sync then reports `partial`.

**Important limitation:** the client always starts from the newest inbox page and stops at the cap. There is **no incremental cursor or Gmail `historyId`**. If a mailbox has more than 500 messages, messages beyond the first 500 may never be imported by repeated syncs. This is a scalability/correctness gap for large inboxes.

## Disconnect

`DELETE /accounts/{account_id}`:

1. Sets `status="disconnected"`.
2. Non-demo with a stored token: decrypt, call Google’s revoke endpoint.
3. On successful revocation, clears `encrypted_refresh_token`.
4. On revocation failure, still disconnects (best effort) and records `provider_revoked: false`.
5. Writes an `account.disconnect` audit event.

Disconnected accounts are excluded from email list/detail queries. Their data remains until `DELETE /data` or account deletion.

## Demo mode

When `DEMO_MODE=true`:

- `POST /accounts/gmail/connect` creates/reconnects the fictional account `demo.student@smartmail.demo`.
- Seeds messages from `packages/shared/fixtures/demo-emails.json`.
- `POST /accounts/{id}/sync` re-runs seeding idempotently.
- No Google credentials or network calls are used.
- `POST /accounts/gmail/auth-url` still requires Google to be configured (it is not demo-gated), so demo users cannot start a real OAuth flow without credentials.

## Live verification status

**Not verified.** This audit reviewed the code and the existing mocked integration tests but did not connect to Google. The following remain unproven against the live provider:

- Consent screen behavior and scope grant.
- Redirect URI registration.
- Token exchange and refresh responses.
- Gmail profile response shape.
- Rate-limit and error payloads.
- Revocation behavior.
- Real-world pagination and attachment detection.

## Related tests

`backend/tests/test_gmail_integration.py` is the largest test module (35 declared tests) and covers OAuth state, token exchange, refresh/rotation, encryption/decryption, metadata parsing, pagination, cap/partial behavior, idempotency, disconnect/revocation, and error paths using mocked HTTP transports.
