# Backend Module 1 — Code Walkthrough (Part 2)
## Services, migrations, configuration files, and tests

**Purpose:** explain the backend code line by line for study and review.
**How to read this:** line ranges are inclusive and refer to the current files. Adjacent lines that do one thing (a docstring, an import block, a constant tuple) are explained together; every executable statement is covered. Blank lines are omitted. Line counts include blank lines and match the current file totals. If you edit a file, line numbers may shift.
**Companion:** [backend-module-1-code-walkthrough.md](backend-module-1-code-walkthrough.md) covers the application shell, API routes, core utilities, database setup, models, and schemas.
**Status:** documentation only; no code was changed.

---

## Service map

```text
api/routes/*.py
  -> auth_service        register / login / reset / audit
  -> session_service     server-side session registry (JWT jti)
  -> account_service     connect / OAuth / disconnect / sync
      -> google_oauth    authorization URL, state, token exchange/refresh/revoke
      -> gmail_client    read-only metadata REST client
      -> import_service  idempotent metadata import + classification
      -> demo_data       fictional seed dataset
      -> token_encryption  Fernet key ring for refresh tokens
  -> email_service       filtering, overrides, feedback, reclassify
      -> classification  pure deterministic rules engine
      -> serializers     ORM -> push camelCase wire contract
  -> analytics_service   dashboard summary and distributions
  -> ai/service          consent-gated, advisory AI analysis
      -> ai/providers    strict output schema + local mock provider
```

The services own business rules and commits. Routes only translate HTTP. Migrations define the schema; tests pin the contracts.

---

## Part A — Services

## 1. `app/services/__init__.py` — 1 line

**Line 1 — module docstring.** Declares the package purpose: business logic independent of HTTP. There is no code and no re-export, so importing `app.services` has no side effects.

---

## 2. `app/services/auth_service.py` — 131 lines

**Line 1 — docstring.** “Authentication + user provisioning.”

**Line 3 — `from __future__ import annotations`.** Lazy annotations; permits `str | None` on Python 3.11 and avoids import cycles in hints.

**Lines 5–7 — standard imports.** `hashlib` hashes the reset nonce; `secrets` generates it; `timedelta` sets its expiry.

**Lines 9–10 — SQLAlchemy imports.** `select` builds queries; `Session` is the unit-of-work type.

**Lines 12–17 — app imports.** `validate_password` enforces the policy; `hash_password`/`verify_password` wrap Argon2id; `as_utc`/`utcnow` normalize time; `AuditEvent` and `User` are models; `UserPreferences` is imported from the engagement module; `session_service` is used by password reset.

**Line 19 — `DEMO_USER_EMAIL`.** The fixed identity of the shared demo account. It is deliberately a reserved, non-routable `.demo` address.

**Lines 22–23 — `EmailAlreadyRegisteredError`.** A typed domain error so the route can map it to HTTP 409 instead of guessing from strings.

**Lines 26–32 — `ensure_preferences`.** Reads the relationship `user.preferences`. If absent, creates `UserPreferences(user_id=user.id)`, adds it, flushes (to assign the id) and returns it. If present, returns it unchanged. It does **not** commit; the caller owns the transaction. Every user is guaranteed a preferences row by this helper.

**Lines 35–51 — `register_user`.**
- Line 36 looks up an existing user by the lower-cased email and uses `scalar_one_or_none`, so zero or one row is expected.
- Lines 37–38 raise `EmailAlreadyRegisteredError` on a duplicate.
- Lines 39–44 build the `User`: display name as supplied, email lower-cased, Argon2id hash, `auth_provider="password"`.
- Line 45 adds it; line 46 flushes to obtain the generated id.
- Line 47 creates the preferences row.
- Line 48 records an `auth.register` audit event with the email as target.
- Lines 49–50 commit and refresh, returning a fully populated instance.

**Lines 54–60 — `authenticate`.** Looks the user up by lower-cased email. Returns `None` when the user is missing, not `active`, or the password does not verify. It intentionally returns the same `None` for every failure, so callers cannot distinguish “no such user” from “wrong password”.

**Lines 63–78 — `get_or_create_demo_user`.** Looks up `DEMO_USER_EMAIL`. If missing, creates a user with `password_hash=None`, `auth_provider="google"`, `is_demo=True`, creates preferences, commits and refreshes. If present, returns it as-is. The demo account is therefore shared and idempotent.

**Lines 81–94 — `issue_password_reset`.**
- The docstring states the anti-enumeration contract: return `None` for unknown, inactive, or passwordless accounts, so the route can always answer 202.
- Line 88 looks up the user by lower-cased email.
- Line 89 returns `None` for missing, inactive, or Google/demo accounts (no password to reset).
- Line 91 generates a 32-byte URL-safe nonce.
- Line 92 stores only the SHA-256 hex digest in `password_reset_nonce_hash`; the plaintext is never persisted.
- Line 93 sets the expiry to now + `ttl_minutes`.
- Line 94 returns the plaintext nonce to the caller.
- It does **not** commit; the route commits. This keeps the service composable.

**Lines 97–121 — `complete_password_reset`.**
- Line 102 validates the new password first, so a weak password fails before any token lookup.
- Lines 103–104 reject an empty token.
- Line 105 hashes the supplied token with SHA-256.
- Lines 106–108 select the user by that hash.
- Lines 109–110 reject a missing or inactive user with a deliberately generic message.
- Line 112 normalizes the stored expiry with `as_utc`, because SQLite returns naive datetimes and PostgreSQL returns aware ones.
- Lines 113–114 reject a missing or past expiry.
- Line 115 replaces the password hash.
- Lines 117–118 consume the nonce by clearing both columns, enforcing single use.
- Line 119 flushes.
- Line 120 revokes every session for the user, so all existing JWTs die immediately.
- Line 121 returns the user. The caller commits.

**Lines 124–131 — `record_audit`.** Adds an `AuditEvent` with optional `user_id`, required `action`, optional `target`, and `meta or {}`. It never commits; audit rows join the caller’s transaction. This is why an audit row and the business change commit atomically.

---

## 3. `app/services/session_service.py` — 88 lines

**Lines 1–7 — docstring.** Explains the design: a session row is created when a token is issued; logout revokes one; password change revokes all; every authenticated request checks the token’s `jti` against this table, so revocation is immediate even though the JWT itself is still unexpired.

**Lines 9–19 — imports.** `timedelta` for expiry; `uuid4` for the session id (which becomes `jti`); `select`/`Session`; `settings` for the default lifetime; `as_utc`/`utcnow`; `UserSession`.

**Lines 22–38 — `new_session`.**
- Line 29 chooses `expires_minutes` or the configured access-token lifetime.
- Lines 30–35 build `UserSession(id=str(uuid4()), user_id=..., label=label[:255], expires_at=utcnow()+minutes)`. The id is a string UUID so it can be embedded in the JWT and stored as `String(36)`.
- Line 36 adds; line 37 flushes; line 38 returns the row. The caller commits.

**Lines 41–52 — `is_active`.**
- Lines 42–46 select the row by both `id` and `user_id`, preventing cross-user probing.
- Lines 47–48 return `False` if missing or already revoked.
- Line 51 normalizes the expiry.
- Line 52 returns `True` only when the expiry exists and is strictly in the future.

**Lines 55–66 — `revoke`.** Returns `False` when no session id is supplied. Looks the row up scoped to the user; returns `False` if missing or already revoked; otherwise sets `revoked_at=utcnow()` and returns `True`. It does not commit.

**Lines 69–78 — `revoke_all`.** Selects every non-revoked session for the user, stamps one shared `now` on each, and returns the count. Using one timestamp keeps the bulk revocation consistent.

**Lines 81–88 — `list_sessions`.** Returns the user’s sessions newest-first by `created_at`. The route adds the `current` flag by comparing each id with the request’s `jti`.

---

## 4. `app/services/token_encryption.py` — 96 lines

**Lines 1–14 — docstring.** Documents the at-rest scheme: Fernet (AES-128-CBC + HMAC); active key from `TOKEN_ENCRYPTION_KEY`; development fallback derived from `SECRET_KEY`; ciphertext stored as `k{version}:{fernet}`; retired keys kept in `TOKEN_ENCRYPTION_KEYS`; legacy unversioned ciphertext still decryptable.

**Lines 16–24 — imports.** `base64` for Fernet key encoding; `hashlib` for derivation and fingerprinting; `Any` for the candidate list type; `Fernet`/`InvalidToken`; `settings`.

**Lines 27–28 — `_material`.** Derives 32 raw bytes as `SHA-256(raw)`. This turns an arbitrary passphrase into valid key material.

**Lines 31–32 — `_fernet_from_raw`.** Wraps `_material(raw)` in URL-safe base64 and constructs a `Fernet`. This is why any non-empty string is a usable key.

**Lines 35–36 — `_fingerprint`.** Returns the first 8 hex characters of `SHA-256(_material(raw))`. It is a short, stable key identifier, not a secret.

**Lines 39–40 — `_active_raw`.** Returns `settings.token_encryption_key`, or, when blank, `SHA-256(settings.secret_key)` as a hex string. The fallback keeps local/demo zero-config but is explicitly rejected in production by config validation.

**Lines 43–52 — `_ring`.**
- Line 45 gets the active key material.
- Lines 46–47 seed the ring with the active key’s fingerprint mapped to its Fernet.
- Lines 48–51 add each retired key from `settings.token_encryption_key_list`, skipping the active key and duplicate fingerprints.
- The result is `{fingerprint: Fernet}`; the active key is always present.

**Lines 55–64 — `_split_version`.**
- Lines 56–57: ciphertext not starting with `k` is legacy; return `(None, ciphertext)`.
- Lines 58–60: a `k` without `:` is malformed; treat as legacy.
- Lines 61–63: split once on `:`; empty version or value also falls back to legacy.
- Line 64 returns `(version, value)`.

**Lines 67–72 — `encrypt_refresh_token`.** Returns `""` for an empty token. Otherwise encrypts with the active Fernet and prefixes `k{fingerprint}:`. Every new ciphertext is self-describing.

**Lines 75–96 — `decrypt_refresh_token`.**
- The docstring fixes the contract: return `None` for anything undecryptable; callers must treat that as “reconnect needed”, never as a silent fallback.
- Lines 82–83 return `None` for empty input.
- Line 84 splits the version header.
- Line 85 builds the key ring.
- Lines 86–87: if the version is known, try only that key.
- Lines 88–90: otherwise (legacy or unknown version) try every trusted key.
- Lines 91–95 try each candidate; on `InvalidToken`/`ValueError` continue; on success return the plaintext.
- Line 96 returns `None` when nothing worked. The active-first ordering makes the common case cheap.

---

## 5. `app/services/google_oauth.py` — 183 lines

**Lines 1–7 — docstring.** Documents the authorization-code flow with a stateless signed `state`, encrypted refresh-token storage, on-demand access-token refresh, and the use of `httpx` so tests can inject a mock transport.

**Lines 9–19 — imports.** `datetime`/`timedelta`/`timezone`; `Any`; `urlencode`; `httpx`; `jwt` and `PyJWTError`; `settings`.

**Lines 21–28 — endpoints.** Token endpoint, authorization endpoint, revocation endpoint, and the Gmail profile endpoint. The comment explains that identity comes from the Gmail profile rather than OpenID userinfo, so only `gmail.readonly` is needed.

**Lines 30–31 — state constants.** `STATE_TTL_MINUTES = 10`; `STATE_AUDIENCE = "smartmail-gmail-oauth"`. The audience prevents a state JWT from being accepted by another feature that shares the secret.

**Lines 34–35 — `OAuthError`.** A typed runtime error for provider rejections; routes map it to HTTP 400.

**Lines 38–56 — `build_auth_url`.**
- The docstring states the scope contract: only `gmail.readonly`, never send/delete/modify.
- Lines 45–53 build the query: `client_id`, `redirect_uri`, `response_type=code`, `scope=settings.gmail_readonly_scope`, `access_type=offline` (to obtain a refresh token), `prompt=consent` (to re-issue consent/refresh token), and the signed `state`.
- Lines 54–55 add `login_hint` when supplied.
- Line 56 URL-encodes and returns the full consent URL.

**Lines 59–68 — `sign_oauth_state`.** Builds a JWT with `sub=user_id`, `aud=STATE_AUDIENCE`, `iat`, `nbf`, and `exp` (now + 10 minutes), then signs with `settings.secret_key` and `settings.jwt_algorithm`. The state is stateless: no server-side storage is needed.

**Lines 71–82 — `verify_oauth_state`.** Decodes with the same secret, the configured algorithm list, and the required audience. Any `PyJWTError` (bad signature, expired, wrong audience) returns `None`. It returns `sub` only when it is a string; otherwise `None`.

**Lines 85–108 — `exchange_code`.**
- Lines 87–88 use the injected client or create a 15-second `httpx.Client`; `owns` records whether this function must close it.
- Lines 90–99 POST the authorization code with client id/secret, redirect URI, and `grant_type=authorization_code`.
- Lines 100–102 close the client only when owned.
- Lines 103–104 raise `OAuthError` on a non-200 response.
- Lines 105–107 parse JSON and require both `refresh_token` and `access_token`; a response missing either is unusable.
- Line 108 returns the token body.

**Lines 111–141 — `refresh_access_token`.**
- Same client ownership pattern.
- Lines 124–132 POST `refresh_token`, client credentials, and `grant_type=refresh_token`.
- Lines 136–137 raise on non-200.
- Lines 138–140 require `access_token`.
- Line 141 returns the body. The docstring notes Google may include a rotated `refresh_token`; the caller is responsible for persisting it.

**Lines 144–158 — `revoke_token`.** POSTs the refresh token to the revocation endpoint as a query parameter. Non-200 raises `OAuthError`. The docstring states callers must not let revocation failure break a user-facing disconnect.

**Lines 161–183 — `fetch_user_email`.**
- GETs the Gmail profile with a bearer header.
- Non-200 raises `OAuthError`.
- Line 180 reads `emailAddress`.
- Lines 181–182 reject a missing or blank address as a provider error.
- Line 183 returns the stripped address. The profile endpoint is authoritative for mailbox identity.

---

## 6. `app/services/gmail_client.py` — 146 lines

**Lines 1–7 — docstring.** States the privacy rule: only metadata (`format=metadata`), never bodies. The metadata shape matches `EmailMessage`/`build_seed_messages`, keeping the rest of the backend provider-agnostic.

**Lines 9–17 — imports and base URL.** `datetime`/`timezone`; `parsedate_to_datetime`; `Any`; `httpx`; `_GMAIL_API = ".../users/me"`.

**Lines 20–21 — `GmailAccessError`.** Typed provider failure for 401/429/other errors.

**Lines 24–31 — `GmailClient.__init__`.** Stores the token; records whether it owns the HTTP client; creates a 20-second client with a bearer header when none is injected. The per-request `_auth_headers` still sends the token explicitly, so an injected client works too.

**Lines 33–35 — `_auth_headers`.** Static helper returning `{"Authorization": "Bearer <token>"}`.

**Lines 37–39 — `close`.** Closes the client only when this instance owns it, so injected test transports are not closed unexpectedly.

**Lines 41–49 — `_get`.** Performs a GET with the bearer header. 401 → `GmailAccessError("...401")`; 429 → rate-limit error; any status ≥400 → generic provider error; otherwise returns parsed JSON. This centralizes error mapping.

**Lines 51–87 — `list_message_ids`.**
- The docstring defines the return contract `(ids, complete)`: `complete=False` only when the cap stopped retrieval early.
- Lines 65–68 import settings lazily (avoiding a module-level config import) and apply default `page_size`/`cap`.
- Lines 70–72 initialize the id list, page token, and a `seen_tokens` set.
- Lines 73–77 build `messages?maxResults=...&q=in:inbox`, appending `pageToken` when present.
- Line 78 fetches the page.
- Lines 79–80 extract ids and extend the result.
- Line 81 reads `nextPageToken`.
- Lines 81–82: no token means the mailbox was fully read → `(ids, True)`.
- Lines 83–85 detect a non-advancing token and raise, preventing an infinite loop.
- Lines 86–87: once the collected ids reach the cap, return `(ids, False)`. Because the cap is checked between pages, a page may overshoot by up to `page_size`; the incomplete flag stays honest.

**Lines 89–125 — `get_message_metadata`.**
- Lines 95–99 request one message with `format=metadata` and only `From`, `To`, `Subject`, `Date` headers. No body is requested.
- Line 100 fetches.
- Line 101 lower-cases header names into a dict.
- Lines 102–104 parse `From` as `Name <address>`; a bare address is used as-is.
- Lines 105–110 split `To` on commas into `{"name": "", "address": ...}` entries.
- Line 111 parses `Date` with the fallback helper.
- Line 112 detects attachments from the payload tree.
- Lines 113–125 return the normalized metadata dict, including `is_unread` from the `UNREAD` label and the Gmail `threadId`.

**Lines 128–137 — `_parse_date`.** Missing input → now (UTC). Parse failure → now (UTC). A naive parsed value is assumed UTC. An aware value is converted to UTC. The fallback prevents a bad `Date` header from aborting a sync.

**Lines 140–146 — `_has_attachments`.** Returns `True` if the payload has a non-empty `filename`; otherwise recurses into `parts`. This finds nested attachments without downloading anything.

---

## 7. `app/services/import_service.py` — 102 lines

**Lines 1–5 — docstring.** Read-only Gmail synchronization; classification uses the same rules engine as the demo; only metadata is stored.

**Lines 7–17 — imports.** `datetime`/`timezone`; `select`/`Session`; models; `RuleInput`/`classify_email`; `GmailClient`; `iso`.

**Lines 20–71 — `new_gmail_messages`.**
- The docstring defines `{"added", "complete"}` and the idempotency contract: already-stored ids and ids repeated within the run are skipped.
- Lines 37–41 load the set of provider message ids already stored for this account.
- Line 43 lists ids and the completeness flag from the client.
- Lines 44–45 initialize `added` and a per-run `seen` set.
- Lines 46–49 skip ids already in the database or already seen this run.
- Line 50 fetches metadata for a new id.
- Line 51 falls back to now when `received_at` is missing.
- Lines 52–64 build `EmailMessage` with metadata only; `to_json` stores the recipient list.
- Lines 65–66 add and flush to get the id.
- Lines 67–68 classify when enabled.
- Line 69 increments `added`.
- Line 70 flushes once more.
- Line 71 returns the result. The caller commits; an exception mid-run therefore leaves nothing committed (as the integration test asserts).

**Lines 74–102 — `_classify_message`.** Builds `received_at` as an ISO string (fallback now), calls `classify_email` with `body=""` because Gmail metadata never includes bodies, and adds a `Classification` row copied from the result. The rules engine degrades to subject+snippet by design.

---

## 8. `app/services/account_service.py` — 274 lines

**Lines 1–2 — docstring.** Mailbox account lifecycle: connect (demo seed or real Gmail OAuth), disconnect, sync.

**Lines 4–21 — imports.** `datetime`/`timezone`; `select`/`Session`; `settings`; models; `auth_service`; `google_oauth`; demo constants and `build_seed_messages`; `GmailClient`/`GmailAccessError`; `new_gmail_messages`; token encryption helpers.

**Lines 24–26 — `list_accounts`.** Returns the user’s accounts oldest-first. The route serializes them.

**Lines 29–33 — `get_account`.** Owner-scoped lookup by account id. Returns `None` when the id belongs to someone else, which the route turns into 404.

**Lines 36–58 — `connect_gmail`.**
- The docstring explains that demo mode seeds immediately, while real credentials must complete OAuth first.
- Lines 44–45 reject a direct connect when Google is configured and demo mode is off, forcing the OAuth flow.
- Lines 47–56 demo path: get-or-create the demo account, force `connected`, stamp `last_synced_at`, seed emails, audit `account.connect`, commit, refresh, return.
- Line 58 otherwise raises “Gmail is not configured”. This branch is reached when neither demo mode nor Google configuration is available.

**Lines 61–66 — `get_gmail_auth_url`.** Raises when Google is not configured; otherwise signs a state for the user and returns the consent URL. The state binds the callback to this user.

**Lines 69–108 — `complete_gmail_oauth`.**
- Line 71 verifies the state and returns the subject.
- Lines 72–73 require the subject to equal the current user id, preventing state replay across accounts.
- Line 75 exchanges the code; line 76 resolves the mailbox address from the profile endpoint.
- Lines 78–84 look for an existing account by `(user_id, provider="gmail", provider_account_id=email)`.
- Lines 86–95 create a new account with `connected`, the read-only scopes, and the encrypted refresh token.
- Lines 96–98 update an existing account: reconnect it and replace the encrypted token.
- Line 99 stamps `last_synced_at`.
- Lines 101–105 audit `account.connect` with provider and OAuth metadata.
- Lines 106–108 commit, refresh, return.
- Note: `tokens["refresh_token"]` is accessed directly. Google normally returns it with `prompt=consent`; if it were omitted, a `KeyError` would escape as a server error rather than a clean 400.

**Lines 111–130 — `_get_or_create_demo_account`.** Owner-scoped lookup by the demo address. If missing, creates a connected account with the read-only scopes and a timestamp, adds and flushes. It returns the account without committing; the caller commits.

**Lines 133–155 — `disconnect_account`.**
- Line 134 marks the account `disconnected` first, so the user-facing state change cannot be lost.
- Line 135 tracks whether provider revocation succeeded.
- Lines 136–145 in non-demo mode with a stored token: decrypt it, and if usable, call `revoke_token`; on success set `revoked=True` and clear the stored credential because it is dead at the provider; on `OAuthError` set `revoked=False` and continue. Revocation is best-effort.
- Lines 146–152 audit `account.disconnect` with `provider_revoked`.
- Lines 153–155 commit, refresh, return. Emails remain stored but become invisible because listing only reads connected accounts.

**Lines 158–197 — `_seed_emails`.**
- Lines 159–162 load the provider ids already stored for the account into a set.
- Lines 163–166 iterate the canonical seed messages, skipping known ids.
- Lines 167–180 create `EmailMessage` rows from the seed dict (metadata only; the seed `body` is not stored).
- Lines 182–194 create the matching `Classification` row from the engine-computed seed values.
- Line 195 counts additions; line 196 flushes; line 197 returns the count.

**Lines 200–263 — `sync_account`.**
- Lines 201–202 reject syncing a non-connected account with `ValueError` (route → 409).
- Lines 204–206 initialize `added`, `complete=True`, `rotated=False`.
- Lines 207–208 in demo mode, re-run the idempotent seed.
- Lines 209–229 in real mode with a stored token:
  - Line 210 decrypts; lines 211–212 raise a reconnect message when decryption fails.
  - Lines 213–220 refresh the access token; if Google returns a rotated refresh token, re-encrypt and store it and set `rotated=True`.
  - Line 221 constructs `GmailClient` with the fresh access token.
  - Lines 222–227 run the import inside `try/finally` so the client always closes; copy `added` and `complete`.
  - Lines 228–229 convert OAuth/Gmail errors into a `ValueError` with context (route → 409/400).
  - If `encrypted_refresh_token` is `None`, the `elif` is skipped entirely: the function records a successful “no new mail” sync without contacting Gmail. That is a quiet edge case worth fixing when sync becomes a job.
- Line 231 stamps `last_synced_at` regardless of outcome.
- Lines 232–234 count all stored messages for the account.
- Lines 235–246 choose status/message: `partial` when the cap truncated the run, otherwise `success` with either “added” or “no new mail”.
- Lines 247–254 add a `SyncEvent` with a short reason and the added count.
- Lines 255–261 audit `account.sync` with `added`, `complete`, `rotated`.
- Line 262 commits; line 263 returns the user-facing dict.

**Lines 266–274 — `get_sync_events`.** Joins `SyncEvent` to `EmailAccount`, scopes by owner, orders newest-first, and limits (default 20). The join is the ownership check.

---

## 9. `app/services/email_service.py` — 317 lines

**Lines 1–5 — docstring.** Queries, overrides, feedback. Filtering/sorting mirrors the web demo so both behave identically; effective values come from the override when present.

**Lines 7–26 — imports.** `dataclass`; `datetime`/`timezone`; `delete`, `func`, `select`; `Session`, `selectinload`; domain constants; models; `auth_service`, `serializers`; `RuleInput`/`classify_email`; `fixture_body`.

**Line 28 — `_PRIORITY_ORDER`.** Maps RED/YELLOW/GREEN to 0/1/2 for sorting; unknown/`None` is handled with a default of 3.

**Lines 31–44 — `EmailQuery`.** A plain dataclass carrying every filter: `search`, `category`, `priority`, `review_only`, `unread_only`, `sender`, `date_from`, `date_to`, `sort`, `page`, `page_size`, and `categories` for multi-category filtering. Defaults match the web client (newest, page 1, size 15).

**Lines 47–54 — `_effective`.** Returns `(category, priority, needs_review)`. An override wins and always clears `needs_review` (a manual decision is not “needs review”). Without a classification it returns `("Other", None, False)`.

**Lines 57–67 — `_load_emails`.** Selects messages joined to accounts, scoped to the user and `status="connected"`, with `selectinload` for classification and override to avoid N+1 queries. Disconnected accounts therefore hide their mail.

**Lines 70–84 — `_load_email`.** Same join plus `id`, scoped by owner and connected status. Returns one row or `None`; this is the ownership gate for every per-email operation.

**Lines 87–117 — `_matches`.**
- Line 88 computes effective values.
- Lines 89–90 apply the optional multi-category set.
- Lines 91–95 case-insensitive substring search across subject, sender name, sender address, and snippet.
- Lines 96–97 single-category filter, ignoring `"all"`.
- Lines 98–103 priority filter: `"all"` is ignored; `"N/A"` matches only `None`; otherwise exact match.
- Lines 104–105 `review_only`.
- Lines 106–107 `unread_only`.
- Lines 108–111 sender substring across address and name.
- Line 112 derives the received day as the first 10 characters of the ISO string.
- Lines 113–116 inclusive `date_from`/`date_to` day comparison.
- Line 117 returns `True` when all filters pass.

**Lines 120–121 — `_sort_key_newest`.** Returns the ISO received timestamp, which sorts correctly because it is normalized UTC.

**Lines 124–150 — `list_emails`.**
- Line 125 loads and filters in Python.
- Lines 127–136 sort: `oldest` ascending; `confidence` descending (missing classification counts as 0.0); `priority` uses a stable two-pass (newest first, then priority bucket); the default is newest-first.
- Line 138 sets `total` after filtering.
- Lines 139–141 clamp `page_size` to at least 1, compute `total_pages` with ceiling division, and clamp the requested page into range.
- Lines 142–143 slice the page and serialize each item with its override.
- Lines 144–150 return the paginated envelope with camelCase keys.

**Lines 153–157 — `get_email`.** Owner-scoped lookup; serializes the full detail with the override. Returns `None` for missing/not-owned.

**Lines 160–162 — `get_email_record`.** Public ORM accessor used by AI analysis and reclassify; it returns the model, not the wire dict.

**Lines 165–205 — `update_classification`.**
- Lines 175–177 load the email or return `None`.
- Lines 179–182 compute the current effective category; `new_category` is the supplied category or the current one; unknown categories raise `ValueError` (route → 422).
- Line 184 picks the supplied priority only when the caller explicitly provided the field; otherwise the current effective priority. This distinguishes “not sent” from “sent as null”.
- Lines 185–186 validate a non-null priority against `PRIORITIES`.
- Line 187 normalizes: bulk categories force `None`.
- Lines 189–194 upsert the override row with the new category and normalized priority.
- Lines 195–197 when a verdict is supplied, store it and append a `Feedback` row.
- Lines 199–202 audit `classification.override`.
- Lines 203–205 commit, refresh the override, and return the serialized classification with override applied.

**Lines 208–224 — `submit_feedback`.** Loads the email; computes effective values; upserts an override that pins the current effective values and records the verdict; appends a `Feedback` row; audits `classification.feedback`; commits; returns the serialized classification. Pinning the values means a later reclassify cannot silently change what the user gave feedback on.

**Lines 227–274 — `reclassify_email`.**
- The docstring states that the stored classification is refreshed, while manual overrides/feedback are untouched and still win in the response.
- Lines 236–238 load the email or return `None`.
- Line 240 gets the full demo fixture body when the message is a seed (so reclassification matches seed-time input); otherwise `""` because real bodies are never stored.
- Lines 241–253 build the rule input and classify.
- Lines 255–266 upsert the classification and copy every computed field.
- Lines 268–271 audit `classification.reclassify` with the classifier version.
- Lines 272–274 commit, refresh, and serialize with the override.

**Lines 277–287 — `reset_overrides`.** Selects every email id owned by the user (regardless of account status), deletes the user’s overrides and feedback for those ids in bulk, audits `classification.reset`, and commits. It does not touch stored classifications.

**Lines 290–297 — `count_corrections`.** Counts overrides with `verdict="incorrect"` joined through messages and accounts to the user. Used by analytics.

**Lines 300–302 — `load_user_emails`.** Public wrapper around `_load_emails` (connected accounts only) for analytics.

**Lines 305–317 — `all_user_emails_any_status`.** Loads every email the user owns regardless of account status, newest-first, with classification and override eager-loaded. Used by data export so a disconnected account’s data can still be exported.

---

## 10. `app/services/classification.py` — 914 lines

This is the heart of the product: a pure, deterministic rules engine. It performs no I/O, no network calls, and no global mutation, and it is parity-tested against the TypeScript implementation.

**Lines 1–19 — docstring.** States the purity contract and the parity contract: identical `category`, `priority`, `needs_review`, `detected_deadline`, `confidence`, and `explanation` for the same input; shared fixtures are the source of truth. It also warns that confidence is a heuristic signal-agreement score, not a calibrated probability.

**Lines 21–28 — imports.** `math` for rounding/ceil; `re`; `dataclass`/`field`; datetime types; domain constants `CLASSIFIER_VERSION`, `REVIEW_THRESHOLD`, `is_bulk_category`.

**Lines 30–38 — `__all__`.** Declares the public surface: constants, `RuleInput`, `ClassificationResult`, `DeadlineResult`, `classify_email`, `detect_deadline`.

**Lines 40–54 — `FREE_EMAIL_DOMAINS`.** A frozen set of consumer mailbox domains. Used for personal-mail detection and free-mail brand impersonation.

**Lines 56–70 — domain signals.** `ACADEMIC_DOMAIN_PARTS` (`.edu`, `.ac.`, “university”, “college”); `SUSPICIOUS_TLDS` (`.info`, `.xyz`, `.ru`, …). These are substring/suffix heuristics.

**Lines 72–92 — `BRANDS`.** Maps a brand keyword to its official domain. Insertion order matters: the first brand found in the display name or body wins, mirroring the JS object.

**Lines 94–115 — `CREDENTIAL_TERMS`.** Phrases that ask for credentials or account verification. Matched as substrings against normalized text.

**Lines 117–129 — `URGENCY_TERMS`.** Pressure language (“immediately”, “final notice”, “suspended”, …).

**Lines 131–141 — `PAYMENT_REQUEST_TERMS`.** Off-channel payment requests (wire transfer, gift card, crypto, fees).

**Lines 143–161 — `SPAM_TERMS`.** Prize/loan/get-rich phrases.

**Lines 163–171 — `NEWSLETTER_TERMS`.** Newsletter/digest markers.

**Lines 173–192 — `PROMO_TERMS`.** Marketing/sale markers.

**Lines 194–213 — `ACADEMIC_TERMS`.** Coursework/exam/faculty vocabulary.

**Lines 215–232 — `JOB_TERMS`.** Recruiting/application vocabulary.

**Lines 234–250 — `FINANCE_TERMS`.** Statements, invoices, payments, balances.

**Lines 252–265 — `WORK_TERMS`.** Meetings, projects, sprints, deliverables.

**Lines 267–285 — `TRANSACTIONAL_TERMS`.** Order/receipt/verification/security notices.

**Lines 287–304 — `AUTOMATED_SENDER_PARTS`.** Local-part fragments typical of automated senders (`no-reply`, `notifications`, `billing`, …).

**Lines 306–314 — `AMBIGUOUS_DEADLINE_PHRASES`.** Vague timing (“next week”, “soon”, “asap”) that must be reported but never turned into a fabricated date.

**Lines 316–321 — `_MONTHS`.** Maps month names/abbreviations to zero-based month numbers (used with `month + 1` when constructing a date).

**Lines 324–335 — `RuleInput`.** Frozen dataclass with `from_name`, `from_address`, `subject`, `snippet`, `body`, `received_at`, `to` (tuple of pairs, default empty), and `has_attachments`. Frozen means the engine cannot mutate its input.

**Lines 338–342 — `DeadlineResult`.** Frozen `(iso, ambiguous, text)`. `iso=None` with `ambiguous=True` means “vague timing recognized, no date invented”.

**Lines 345–355 — `ClassificationResult`.** Frozen output with priority, category, confidence, explanation, suggested action, detected deadline, needs-review flag, classifier version, and classified-at timestamp.

**Lines 358–366 — `_Draft`.** Mutable internal working record before finalization. Keeping it separate lets detectors fill fields incrementally, while `_finalize` applies the cross-cutting rules once.

**Lines 369–370 — `_normalize`.** Lower-cases and collapses whitespace. All text matching uses this, so phrases are stable regardless of formatting.

**Lines 373–375 — `_domain_of`.** Returns everything after the last `@`, lower-cased; `""` when there is no `@`.

**Lines 378–382 — `_local_part_of`.** Returns everything before the last `@`, lower-cased. The comment documents the deliberate JS quirk: with no `@` (index -1) it drops the final character, matching `slice(0, -1)`. This keeps parity exact.

**Lines 385–386 — `_count_matches`.** Counts how many needles occur in the haystack. Each needle contributes at most one, so a repeated phrase is one signal.

**Lines 389–393 — `_first_match`.** Returns the first needle found, preserving tuple order. Used for explanations that quote the matched phrase.

**Lines 396–397 — `_is_academic_domain`.** True when any academic fragment appears in the domain.

**Lines 400–401 — `_is_suspicious_domain`.** True when the domain ends with any suspicious TLD.

**Lines 404–405 — `_clamp`.** Clamps to `[low, high]`.

**Lines 408–412 — `_js_round2`.** Reproduces JavaScript’s `Math.round(x*100)/100` half-up behavior (including negative handling) so confidence values match the TypeScript engine exactly. Floating-point rounding is a classic parity trap.

**Lines 415–425 — `_parse_iso`.** Empty → `None`; replaces `Z` with `+00:00`; `fromisoformat`; assumes UTC when naive; returns `None` on `ValueError`.

**Lines 428–429 — `_iso_day`.** Converts to UTC and returns the date as `YYYY-MM-DD`.

**Lines 432–433 — `_add_days`.** Adds whole days to a datetime.

**Lines 436–499 — `detect_deadline`.**
- Lines 439–440 normalize text and parse the received timestamp (fallback now).
- Lines 442–444 check ambiguous phrases first; if found, return `(None, True, phrase)` so the caller flags review without inventing a date.
- Lines 446–448 match `YYYY-MM-DD` and return it verbatim.
- Lines 450–458 match `D/M/YYYY` or `D-M-YYYY`, validate month 1–12 and day 1–31, and normalize via `_iso_day`.
- Lines 460–469 match `D Month [YYYY]`; missing year uses the received year; invalid month falls through.
- Lines 471–480 match `Month D[, YYYY]`; same year fallback.
- Lines 482–492 match `in/within N hours|hrs|days|weeks`; hours convert to days with ceiling, weeks multiply by 7, and the result is added to the received date.
- Lines 494–495 match `tomorrow` → received + 1 day.
- Lines 496–497 match `today` → received day.
- Line 499 returns no deadline and not ambiguous.
- Note: `datetime(year, month, day)` can raise `ValueError` for an impossible calendar date (e.g. 31 February) because only coarse bounds are checked. The rules are tuned for typical email phrasing.

**Lines 502–509 — `_days_until`.** Parses both values; returns 0 if either fails; zeroes the time components and rounds the day difference. Using dates, not durations, avoids time-of-day drift.

**Lines 512–525 — `_finalize`.** Bulk categories force priority `None`; `needs_review` is true when the detector asked for it or confidence is below `REVIEW_THRESHOLD` (0.55); confidence is clamped and JS-rounded; the classifier version and classified-at timestamp are stamped. This is the single place cross-cutting output rules apply.

**Lines 528–540 — `_priority_from_deadline`.** No deadline → fallback. Negative days (past) → fallback. Within `red_days` → RED; within `yellow_days` → YELLOW; otherwise fallback. Callers pass 3/7 for academic and finance.

**Lines 543–611 — `_detect_phishing`.**
- Lines 544–550 find the first brand keyword in the normalized display name or body, recording its official domain.
- Line 552 `impersonates_brand`: a brand is present and the sender domain does not end with the official domain.
- Line 553 `free_mail_impersonation`: a brand is present and the sender uses a free mailbox.
- Lines 554–556 `lookalike`: the brand appears inside the domain, or the domain contains a suspicious prefix such as `secure-`, `verify.`, `account-`, etc.
- Line 557 `suspicious_tld`.
- Lines 559–562 count credential, urgency, and payment signals and detect a generic greeting (“Dear customer/user/…”).
- Lines 564–570 domain score: +0.45 impersonation/free-mail, +0.2 suspicious TLD, +0.2 lookalike.
- Lines 572–583 content score: +0.3 for one credential term, +0.15 for a second, +0.15 for urgency combined with credentials, +0.3 for a payment request, +0.1 for a generic greeting.
- Line 584 clamps the total.
- Lines 585–586 below 0.45 → not phishing (let other detectors decide).
- Lines 588–600 build human-readable evidence strings for each signal that fired.
- Line 602 `strong = score >= 0.65`.
- Lines 603–611 return a `_Draft`: category `Suspected Phishing`, no priority (bulk), confidence `0.6 + score*0.35` capped at 0.92 when strong, else a cautious 0.5; explanation lists evidence; action warns not to click or enter credentials; `needs_review` is true when not strong.

**Lines 614–646 — `_detect_academic`.**
- Line 615 checks the academic domain.
- Lines 616–618 require at least one academic term for an academic domain, otherwise two.
- Line 620 detects a deadline from subject+body (not snippet) so body dates count.
- Line 621 maps the deadline to priority with 3/7-day thresholds, default GREEN.
- Line 622 confidence: 0.6 base, +0.15 academic domain, +0.05 per term (max 3), +0.05 with a deadline, capped 0.95.
- Lines 624–630 build an explanation that differs for institutional vs term-based matches and mentions the deadline when present.
- Lines 631–636 choose the action by priority.
- Lines 638–646 return the draft with `needs_review=dl.ambiguous`, so vague timing is flagged.

**Lines 649–705 — `_detect_job`.**
- Lines 650–651 require at least one job term.
- Lines 653–659 compute interview, offer, recruiter, application, and rejection signals.
- Lines 661–662 require at least one strong structural signal, not just vocabulary.
- Line 664 detects a deadline.
- Lines 665–667 set neutral defaults.
- Lines 669–672 rejection → GREEN, keep for records.
- Lines 673–676 offer → RED, respond within the window.
- Lines 677–686 interview: with a date, RED if 0–7 days out else YELLOW; without a date, YELLOW and reply to schedule.
- Lines 687–690 recruiter outreach → YELLOW.
- Lines 691–694 otherwise application status → GREEN.
- Line 696 confidence: 0.6 + 0.15 with a deadline + 0.06 per term (max 3), capped 0.92.
- Lines 697–705 return the draft with ambiguous-deadline review flagging.

**Lines 708–748 — `_detect_finance`.**
- Line 709 counts finance terms.
- Lines 710–712 `looks_like_bank` when the domain or text mentions bank/statement/invoice/billing/payment.
- Lines 713–714 require two term matches or a bank-like signal.
- Line 716 detects a deadline.
- Line 717 `no_action` if the text says no action is required.
- Line 718 `urgent_failure` for declined/failed payments.
- Lines 719–721 `action_required` when not `no_action` and the text asks for action or mentions due/overdue/failure.
- Lines 722–727 priority: urgent failure → RED; action required → deadline-based 3/7 with YELLOW fallback; otherwise deadline-based with GREEN fallback.
- Lines 729–735 explanation distinguishes action-required vs routine and mentions the date.
- Lines 736–748 return the draft with confidence 0.6 + 0.06/term (max 3) + 0.1 deadline + 0.1 action, capped 0.93; action text matches urgency; ambiguous deadlines flag review.

**Lines 751–769 — `_detect_newsletter`.**
- Line 752 finds an explicit newsletter term in the body or subject.
- Line 753 checks for an unsubscribe link.
- Line 754 defines `bulk_like`: unsubscribe present, not a free mailbox, and fewer than two promo terms (so a sale email is not mislabeled a newsletter).
- Lines 755–756 require explicit or bulk-like.
- Lines 757–760 choose an explanation that names the matched term or the unsubscribe heuristic; both state bulk mail is excluded from priority.
- Lines 761–769 return category `Newsletters`, no priority, confidence 0.85 explicit / 0.65 heuristic, no review.

**Lines 772–784 — `_detect_promotion`.** Requires at least two promo terms; confidence 0.6 + 0.08 per term (max 3), capped 0.9; no priority; explanation counts signals; no review.

**Lines 787–806 — `_detect_notification`.**
- Line 788 checks the local part for automated fragments.
- Line 789 checks for at least one transactional term.
- Lines 790–791 require one of the two.
- Line 792 detects an action request (“action required”, failed, declined, suspended, verify).
- Lines 793–795 build an explanation that mentions a requested confirmation when applicable.
- Lines 796–806 return `Notifications`, YELLOW when action is requested else GREEN, confidence 0.6 + 0.15 transactional + 0.1 automated capped 0.9, and a matching action string.

**Lines 809–822 — `_detect_work`.** Requires at least two work terms; `urgent` when deadline/asap/today/tomorrow appears; YELLOW if urgent else GREEN; confidence 0.55 + 0.07 per term (max 3) capped 0.85; explanation counts signals.

**Lines 825–839 — `_detect_personal`.** Only applies to free-mail domains. `conversational` matches greetings/thanks/catch-up/dinner/birthday/weekend/love. Returns `Personal`, GREEN, confidence 0.75 conversational / 0.6 otherwise, and flags review when not conversational (a free-mail sender with no personal cues is ambiguous).

**Lines 842–914 — `classify_email`.**
- Line 844–845 default `classified_at` to now in UTC `Z` form.
- Lines 847–849 derive domain, local part, and the normalized haystack from subject + snippet + body.
- Lines 851–853 phishing first: it is the highest-stakes category and short-circuits everything else.
- Lines 855–868 spam with at least two spam terms, no priority, confidence 0.65 + 0.08/signal capped 0.9.
- Lines 870–872 academic.
- Lines 874–876 job/career.
- Lines 878–881 newsletter (computed after job but before finance, so a newsletter with financial vocabulary stays a newsletter when it qualifies).
- Lines 883–885 finance.
- Lines 887–889 promotion.
- Lines 891–893 work.
- Lines 895–897 notification.
- Lines 899–901 personal.
- Lines 903–914 fallback `Other`, GREEN, confidence 0.35, explanation says signals were insufficient, action asks the user to review, `needs_review=True`. `_finalize` keeps GREEN because `Other` is not bulk.

The precedence order is the product decision: phishing > spam > academic > job > newsletter > finance > promotion > work > notification > personal > other.

---

## 11. `app/services/analytics_service.py` — 121 lines

**Lines 1–6 — docstring.** Mirrors the web `summarize`/`computeAnalytics`; bulk categories contribute to `notApplicable` and never to priority counts.

**Lines 8–15 — imports and keys.** `date`/`datetime`/`timezone`; `CATEGORIES`; `EmailMessage`; `_PRIORITY_KEYS = ("RED","YELLOW","GREEN","N/A")` fixes output order.

**Lines 18–25 — `_effective`.** Same override-first logic as the email service, duplicated intentionally to keep analytics independent of query code.

**Lines 28–33 — `_deadline_days`.** Parses a `YYYY-MM-DD` deadline; invalid → -1; returns whole days from today.

**Lines 36–87 — `summarize`.**
- Lines 37–41 initialize priority counts, a category count for every known category, counters, the deadline list, and today in UTC.
- Lines 43–57 per email: compute effective values; increment category; increment priority or `notApplicable`; count review, academic, job/career, and unread.
- Lines 59–73 when a classification has a deadline and it is today or later, append a dashboard item with email id, subject, sender, deadline, confidence, effective category, and priority.
- Line 75 sorts deadlines ascending.
- Lines 77–87 return counts, `notApplicable`, `needsReview`, `academic`, `jobCareer`, `total`, `unread`, per-category counts, and the first six upcoming deadlines.

**Lines 90–121 — `compute`.**
- Lines 91–97 build the priority distribution in fixed order; `N/A` counts `None` priorities.
- Lines 99–102 build the category distribution in `CATEGORIES` order.
- Lines 104–108 bucket emails by received date (`""` when missing) and emit sorted `{date, count}`.
- Line 110 counts needs-review.
- Line 111 sets total.
- Lines 113–121 return distributions, volume, needs-review, corrections, `correctionRate` (0.0 when empty), and total.

---

## 12. `app/services/serializers.py` — 99 lines

**Lines 1–5 — docstring.** One place defines the camelCase wire contract so it stays in sync with `apps/web/src/lib/types.ts`.

**Lines 7–11 — imports.** `datetime`/`timezone`; the ORM types used in signatures.

**Lines 14–19 — `iso`.** `None` → `None`; naive values are assumed UTC; everything is converted to UTC and rendered as ISO 8601 with `Z` instead of `+00:00`. This is the canonical timestamp format for the API.

**Lines 22–40 — `classification_out`.** The override wins for category and priority; `needs_review` is forced `False` under an override. Returns camelCase fields including `isManualOverride` and `feedbackVerdict`. Confidence, explanation, action, deadline, and version always come from the stored classification.

**Lines 43–61 — `email_list_item_out`.** Returns the list-item shape: ids, sender object, recipients, subject, snippet, ISO received time, unread/attachment flags, and nested classification (or `None`).

**Lines 64–67 — `email_out`.** Reuses the list item and adds `body=""`. The empty string is the explicit statement that bodies are never persisted or returned.

**Lines 70–79 — `account_out`.** Returns id, provider, address, status, granted scopes, and ISO timestamps.

**Lines 82–89 — `user_out`.** Returns id, display name, email, auth provider, and demo flag. It never exposes the password hash or reset nonce.

**Lines 92–99 — `sync_event_out`.** Returns account id, ISO time, status, message, and added count. The untyped `event` parameter is annotated `# noqa: ANN001`.

---

## 13. `app/services/demo_data.py` — 205 lines

**Lines 1–16 — docstring.** The canonical dataset is `packages/shared/fixtures/demo-emails.json`, generated from the web demo data. It stores relative day offsets and templated bodies so the demo looks fresh; both loaders expand tokens identically. It contains no real people or messages. Classification is computed at seed time by the rules engine, and the fixture’s `expected` labels are asserted by the parity tests.

**Lines 18–26 — imports.** `json`, `re`, `dataclass`, datetime types, `Path`, and the classifier types.

**Lines 28–29 — constants.** The demo address and the single read-only Gmail scope.

**Line 31 — `_FIXTURE_PATH`.** `Path(__file__).resolve().parents[3]` walks from `backend/app/services/demo_data.py` up to the repo root, then into `packages/shared/fixtures/demo-emails.json`. This makes the backend and web read the same file.

**Lines 34–66 — `_Seed`.** A frozen dataclass holding the fixture fields plus the engine-computed `classification`. `category`, `priority`, and `needs_review` are properties that proxy the classification, so analytics/tests can use the seed directly.

**Lines 69–70 — `_longdate`.** Formats “D Month YYYY” (e.g. “12 October 2026”) for body tokens.

**Lines 73–85 — `_expand_body`.**
- The inner `_replace` parses `prefix:offset`, computes `base + offset days`, and returns either a long date or an ISO date.
- Line 85 substitutes every `{{name:±n}}` token. This is why the demo bodies always contain plausible future/past dates.

**Lines 88–94 — `_load_fixture`.** Raises a clear `FileNotFoundError` with the regeneration command when the shared fixture is missing; otherwise reads and parses JSON as UTF-8.

**Lines 97–109 — `_classify`.** Builds a `RuleInput` from the fixture, expands the body relative to `base`, and classifies at `received_at`. It returns the `ClassificationResult`.

**Lines 112–143 — `_build_seeds`.**
- Loads the fixture; computes `base` as midnight UTC.
- For each email: reads the offset, hour, and minute; computes `received_at` as `base - max(0, -offset) days` at that hour/minute (negative offsets become past dates; zero/positive offsets clamp to today); classifies; and appends a `_Seed` carrying both expected and computed values.
- `days_ago = max(0, -offset)` normalizes the sign for consumers.

**Line 147 — `SEEDS`.** Materialized once at import time from the current UTC date. This is process-level state, but it is immutable data and dates are relative, so it stays fresh per process.

**Lines 150–162 — `fixture_body`.** Finds the fixture email by provider id and re-expands its body relative to that message’s own received date (midnight), so reclassification is stable. Returns `None` for non-seed messages. Bodies are never persisted.

**Lines 165–205 — `build_seed_messages`.** Materializes the fixture into plain dicts with absolute timestamps for the demo seeding path. It recomputes `base` from `now`, expands the body (used in memory only), classifies, and returns every field the seeder needs, including the computed classification values. This is the bridge between the shared fixture and `_seed_emails`.

---

## 14. `app/services/ai/__init__.py` — 32 lines

**Lines 1–9 — docstring.** The AI adapter is replaceable and Phase 6. Only a local deterministic mock exists; no external service is contacted; email content never leaves the process until a real provider is approved. The rules engine remains authoritative: AI is advisory, strictly validated, and cannot change mailbox or classification state.

**Lines 11–20 — imports.** Re-exports the provider contract, result/input models, errors, mock, factory, and the orchestration functions.

**Lines 22–32 — `__all__`.** Declares the package’s public surface. Importing `app.services.ai` therefore exposes a stable API for routes and tests.

---

## 15. `app/services/ai/providers.py` — 152 lines

**Lines 1–6 — docstring.** Defines the provider contract, strict output schema, and the local mock. The mock reuses the rules engine so schema validation, consent gating, and fallback semantics are testable without credentials.

**Lines 8–15 — imports.** `Literal`, `Protocol`; Pydantic `BaseModel`, `ConfigDict`, `Field`, `field_validator`; domain constants; `RuleInput`/`classify_email`.

**Lines 17–31 — `CATEGORY_LITERAL` / `PRIORITY_LITERAL`.** Literal types enumerate the allowed categories and priorities (including `None`). They make the schema self-documenting and reject unknown strings at parse time.

**Lines 34–39 — errors.** `AIUnavailableError` for disabled/unprovisioned AI; `ConsentRequiredError` for missing consent. Routes map them to 409 and 403 respectively.

**Lines 42–57 — `AIAnalysisInput`.** `extra="forbid"` and defaulted metadata fields. The docstring notes bodies are included only for the local mock, which does not leave the process.

**Lines 60–92 — `AIAnalysisResult`.**
- `extra="forbid"` prevents a provider from smuggling extra fields past the boundary.
- Fields: category, priority, confidence in `[0,1]`, explanation and action (0–500 chars), optional deadline, needs-review flag, provider, provenance.
- Lines 80–85 validate the category against `CATEGORIES` (belt-and-braces on top of the Literal).
- Lines 87–92 validate the priority against `PRIORITIES`.

**Lines 95–100 — `AIProvider` Protocol.** Requires a `name` and an `analyze(input) -> AIAnalysisResult` method. Any provider implementing this can be registered.

**Lines 103–136 — `MockAIProvider`.**
- `name = "mock"`; the constructor stores provenance (default “mock-local-rules-engine”).
- `analyze` uses the input’s `received_at` or a 1970 fallback, calls the rules engine, and maps its result into `AIAnalysisResult` with provider/provenance. Because it calls the same engine, its output is deterministic and auditable.

**Lines 139 — `_PROVIDERS`.** The registry maps `"mock"` to the mock class. Adding a real provider means registering another class here behind the same protocol.

**Lines 142–152 — `get_provider`.** Chooses the requested name or `"mock"`; raises `AIUnavailableError` for an unprovisioned name; otherwise instantiates it. There is no network path in this build.

---

## 16. `app/services/ai/service.py` — 144 lines

**Lines 1–6 — docstring.** AI orchestration: consent gating, provider dispatch, and rules-fallback merge. The stored rules classification is authoritative; on disagreement the rules win, the message is flagged, and nothing is written to the mailbox.

**Lines 8–24 — imports.** datetime; `Session`; `settings`; `User`; provider types; `auth_service`, `email_service`, `serializers`; `fixture_body`.

**Lines 27–28 — `_iso_now`.** Returns the current UTC time as `...Z`.

**Lines 31–51 — `_rules_snapshot`.** Converts a stored classification into a camelCase advisory dict. When there is no classification, returns a conservative `Other`/`None`/0.0 snapshot with `needsReview=True`, so the response is always well-formed.

**Lines 54–63 — `_ai_snapshot`.** Converts an `AIAnalysisResult` into the same camelCase shape. Keeping both snapshots symmetric makes the comparison and the client rendering trivial.

**Lines 66–78 — `ai_status`.** Ensures a preferences row exists and commits; returns whether AI is enabled, the provider (only when enabled), that consent is required, the consent version, the user’s consent flag, and the invariants `strictSchemaValidation`, `metadataOnly`, `rulesAuthoritative`.

**Lines 81–144 — `analyze_email_with_ai`.**
- Lines 88–90 load the owner-scoped email record; `None` → route returns 404.
- Line 92 ensures preferences.
- Lines 93–94 raise `ConsentRequiredError` when consent is absent.
- Lines 96–97 raise `AIUnavailableError` when AI is disabled.
- Line 99 resolves the provider from settings.
- Lines 101–113 build the input: ISO received time, the full demo fixture body for seeds (else `""`), sender, subject, snippet, attachment flag. Then call the provider.
- Line 115 builds the rules snapshot.
- Lines 116–120 compute consensus only when category, priority, and detected deadline all agree.
- Line 121 recommends the AI snapshot on consensus; on disagreement recommends the rules snapshot with `needsReview=True`.
- Line 122 flags review on disagreement, or if either side already asked for review.
- Lines 124–130 audit `ai.analyze` with provider and consensus.
- Line 131 commits the audit (no classification change).
- Lines 133–144 return `emailId`, provider, provenance, `applied=False`, consensus, needsReview, both snapshots, the recommendation, and a generated timestamp. `applied=False` is the hard guarantee that AI never mutates state.

---

## Part B — Migrations and configuration files

## 17. `migrations/env.py` — 57 lines

**Line 1 — docstring.** Alembic reads `DATABASE_URL` from application settings.

**Lines 3–12 — imports.** `fileConfig`; Alembic `context`; `engine_from_config`, `pool`; `settings`; `Base`; `models` imported for its side effect of registering every table on `Base.metadata`.

**Lines 14–15 — config.** Reads the Alembic config and overrides `sqlalchemy.url` with `settings.database_url`, so there is exactly one source of truth for the URL.

**Lines 17–18 — logging.** Applies the ini logging config when a config file is present.

**Line 20 — `target_metadata`.** Points autogenerate at the application metadata.

**Lines 23–32 — `run_migrations_offline`.** Configures with the URL, metadata, `literal_binds=True`, named parameters, and `compare_type=True`, then runs migrations inside a transaction. Offline mode emits SQL without connecting.

**Lines 35–51 — `run_migrations_online`.**
- Lines 36–37 copy the config section and inject the URL.
- Lines 38–42 create an engine with `NullPool` (no pooled connections during a migration).
- Lines 43–49 configure with the connection, metadata, `compare_type=True`, and `render_as_batch=...startswith("sqlite")`. Batch mode is required for SQLite `ALTER TABLE` emulation; PostgreSQL uses normal DDL.
- Lines 50–51 run migrations in a transaction.

**Lines 54–57 — dispatch.** Offline mode calls the offline runner; otherwise the online runner.

---

## 18. `migrations/versions/3820e7a8db00_initial_schema.py` — 231 lines

**Lines 1–7 — revision header.** Docstring, revision id `3820e7a8db00`, no parent (the root revision), and creation date.

**Lines 8–13 — imports.** `__future__` annotations; typing; `op`; `sqlalchemy as sa`.

**Lines 16–19 — revision metadata.** `revision`, `down_revision=None`, and empty branch/dependency labels.

**Lines 22–183 — `upgrade`.**
- **Users (24–39):** string UUID primary key; display name (120); email (320); nullable password hash (Google/demo accounts have none); auth provider (20); nullable Google subject (unique); status (20); demo flag; created/updated timestamps. A unique index on email enforces one account per address.
- **Audit events (41–52):** UUID id; nullable user id with `ON DELETE SET NULL` (audit survives user deletion); action (60); target (120); JSON meta; created timestamp indexed for time queries.
- **Consent records (54–65):** user id with `ON DELETE CASCADE`; consent type (40); version (20); granted flag; created timestamp; indexed by user. This is the audit trail of consent decisions.
- **Email accounts (67–83):** user id cascade; provider; provider account id (320); status; JSON granted scopes; nullable encrypted refresh token (text); nullable last-synced timestamp; timestamps; unique `(user_id, provider, provider_account_id)` named `uq_account_identity`; indexed by user.
- **User preferences (85–99):** user id cascade; default view; theme; review threshold; AI consent; JSON notifications; sync interval; updated timestamp; **unique** index on user id enforces one preferences row per user.
- **Email messages (101–121):** account id cascade; provider message id (128); thread id; sender name/address; JSON recipients; subject (500); snippet text; received timestamp; unread/attachment flags; created timestamp; unique `(account_id, provider_message_id)` named `uq_message_identity` (the idempotency guarantee); indexed by account and received time. There is deliberately **no body column**.
- **Sync events (123–135):** account id cascade; status; message text; added count; created timestamp; indexed by account and time.
- **Classification overrides (137–148):** email id cascade; category; nullable priority; nullable verdict; updated timestamp; **unique** index on email id (one override per email).
- **Classifications (150–167):** email id cascade; category; nullable priority; confidence; explanation text; suggested action (300); detected deadline (10, `YYYY-MM-DD`); needs-review flag; classifier version (40); classified/updated timestamps; **unique** index on email id (one classification per email).
- **Feedback (169–181):** email id cascade; user id cascade; verdict; created timestamp; indexed by email and user. This is an append-only history, so multiple verdicts per email are allowed.

**Lines 186–231 — `downgrade`.** Drops indexes and tables in the exact reverse dependency order: feedback → classifications → overrides → sync events → messages → preferences → accounts → consent → audit → users. Batch mode is used for index drops so the same code works on SQLite.

---

## 19. `migrations/versions/b2f1a3c4d5e6_session_registry_password_reset.py` — 55 lines

**Lines 1–12 — docstring and header.** Revision `b2f1a3c4d5e6`, parent `3820e7a8db00`. Explains the session table bound to JWT `jti` and the single-use reset nonce. The downgrade note says pre-revision tokens (no `jti`) are rejected, forcing re-login.

**Lines 13–24 — imports and metadata.** Standard Alembic imports; revision identifiers.

**Lines 27–44 — `upgrade`.**
- Lines 28–30 add two nullable columns to `users`: `password_reset_nonce_hash` (64, SHA-256 hex) and `password_reset_nonce_expires_at` (timezone-aware).
- Lines 32–42 create `user_sessions`: UUID id (the `jti`), user id cascade, label (255), created/expires timestamps, nullable revoked timestamp, primary key.
- Lines 43–44 index `user_id` for fast per-user revocation/listing.

**Lines 47–55 — `downgrade`.** Drops the index and table, then drops the two user columns in reverse order. This is a destructive rollback: all sessions and pending reset tokens are lost.

---

## 20. `pyproject.toml` — 45 lines

**Lines 1–3 — build system.** setuptools ≥68 with the standard backend. The backend is installable as a package.

**Lines 5–9 — project metadata.** Name `smartmail-backend`, version `0.3.0` (mirrors `FastAPI(version=...)`), description, README, Python ≥3.11.

**Lines 11–23 — runtime dependencies.**
- `fastapi` and `uvicorn[standard]` (web).
- `sqlalchemy` 2.0.x and `alembic` 1.13–1.14 (persistence/migrations).
- `pydantic` 2.x and `pydantic-settings` (validation/config).
- `argon2-cffi` (password hashing).
- `pyjwt` (tokens and OAuth state).
- `email-validator` (email fields).
- `httpx` (Google REST calls and tests).
- `cryptography` (Fernet).
- **No PostgreSQL driver** (`psycopg`/`psycopg2`) is listed, even though `.env.example` documents a `postgresql+psycopg://` URL. This is the concrete gap behind “PostgreSQL unverified”.

**Lines 25–30 — `dev` extra.** `pytest`, `httpx`, `pytest-cov`. Tests are not installed by default.

**Lines 32–33 — package discovery.** Includes only `app*`, so `migrations` and `tests` are not packaged.

**Lines 35–42 — pytest config.** `testpaths=["tests"]`, quiet mode, and warning filters: ignore `DeprecationWarning` and Pydantic’s benign `UnsupportedFieldAttributeWarning` (emitted for alias generators on optional unions).

**Lines 44–45 — coverage config.** Measures `app` only.

---

## 21. `alembic.ini` — 41 lines

**Lines 1–2 — comment.** The URL is intentionally blank because `migrations/env.py` reads `DATABASE_URL` from settings.

**Lines 3–7 — `[alembic]`.** `script_location=migrations`; `prepend_sys_path=.` so `app` imports resolve; OS-specific version path separator; empty `sqlalchemy.url`.

**Lines 9–16 — logger/handler/formatter registries.** Declare root, SQLAlchemy, and Alembic loggers, one console handler, and one generic formatter.

**Lines 18–31 — logger levels.** Root WARN; `sqlalchemy.engine` WARN (quiet SQL); `alembic` INFO.

**Lines 33–40 — handler/formatter.** Console handler to `sys.stderr` with a level/name/message format and `HH:MM:SS` timestamps.

---

## Part C — Test suite

The suite runs with `pytest` from `backend/`. `conftest.py` configures the environment before importing the app, so the cached settings object sees the test values. Every test gets a fresh schema and a cleared rate limiter.

## 22. `tests/conftest.py` — 64 lines

**Lines 1–6 — docstring.** A dedicated SQLite database recreated per test; the environment is set before importing the app so the cached `Settings` picks it up.

**Lines 8–15 — environment defaults.** `DATABASE_URL=sqlite:///./test_smartmail.db`, a long test secret, `DEMO_MODE=true`, `ENVIRONMENT=test`. `setdefault` means an explicit environment wins.

**Lines 17–23 — imports after env setup.** `pytest`; `TestClient`; `models` for metadata registration; `Base`; `engine`; `app`. The `# noqa: E402` comments acknowledge the intentional late imports.

**Lines 26–30 — `_clean_db` (autouse).** Drops and recreates every table before each test, yielding afterward. This gives full isolation without transactions.

**Lines 33–39 — `_clean_rate_limiter` (autouse).** Clears the in-process limiter before and after each test, so limits from one test cannot leak into another.

**Lines 42–45 — `client`.** Builds a `TestClient` inside a context manager so the lifespan runs. Depends on `_clean_db`.

**Lines 48–54 — `register` helper.** Posts a registration with defaults and asserts 201, returning the parsed body. Failures print the response text for debugging.

**Lines 57–58 — `auth_headers`.** Formats a bearer header.

**Lines 61–64 — `user_and_headers`.** Registers the default user and returns `(user, headers)` for tests that need both.

---

## 23. `tests/test_auth.py` — 173 lines

**Lines 1–3 — imports.** `auth_headers`, `register`.

**Lines 6–13 — register shape.** Asserts a token, `tokenType="bearer"`, the display name/email, `authProvider="password"`, and `isDemo=False`.

**Lines 16–22 — duplicate email.** A second registration with the same email returns 409.

**Lines 25–39 — password policy.** A too-short password and a long single-class password both return 422. Crucially, the submitted password must not appear in the 422 body, pinning the sanitized error envelope.

**Lines 42–48 — login.** Wrong password → 401; correct → 200 with the right email.

**Lines 51–56 — logout.** The same unexpired JWT is accepted before logout and rejected after, proving the server-side session check (not JWT expiry) enforces revocation.

**Lines 59–91 — password reset round trip.** Registers, creates two sessions, confirms both work. Requests a reset (202) and reads `devResetToken` (test env exposes it). Confirms the reset with a new password (200) and gets a fresh token. Both old sessions now 401; the fresh token works; the new password logs in. This covers nonce issuance, single use, session revocation, and re-login.

**Lines 94–100 — bad reset token.** Returns 400.

**Lines 103–123 — session listing and revocation.** Creates two sessions, lists them (length 2), finds the current and the other by the `current` flag, revokes the other (204), then verifies the revoked token is 401 and the current one still works.

**Lines 126–135 — rate limit.** Twenty-one login attempts trigger 429, with a `Retry-After` header, `error="http_error"`, and a “too many requests” detail.

**Lines 138–144 — rate limit disabled.** Monkeypatches `rate_limit_enabled=False`; all 21 attempts return 401, proving the limiter is bypassed.

**Lines 147–149 — unauthenticated `/me`.** No header and a garbage bearer both return 401.

**Lines 152–156 — authenticated `/me`.** Returns the registered email.

**Lines 159–162 — demo login.** `POST /auth/demo` returns a user with `isDemo=True`.

**Lines 165–167 — reset anti-enumeration.** An unknown email still returns 202.

**Lines 170–173 — legacy routes removed.** `GET /auth/google/start` returns 404, documenting that Gmail OAuth moved under `/accounts/gmail/*`.

---

## 24. `tests/test_accounts.py` — 72 lines

**Lines 3–11 — helpers.** `_connected` registers a user, connects the demo Gmail account, and returns headers.

**Lines 14–26 — demo provisioning.** Connect returns 200 with provider gmail, status connected, the read-only scope, and a last-synced timestamp. The email list total equals `len(SEEDS)`.

**Lines 29–37 — idempotent connect.** Connecting twice leaves one account and the same seed count.

**Lines 40–49 — sync success.** Syncing a seeded account reports success with `added=0` (nothing new) and records exactly one sync event.

**Lines 52–59 — disconnect hides mail.** Disconnect returns `disconnected`; the email list total becomes 0 because listing only reads connected accounts.

**Lines 62–67 — sync disconnected.** Returns 409.

**Lines 70–72 — auth required.** Listing and connecting without a token return 401.

---

## 25. `tests/test_emails.py` — 87 lines

**Lines 7–15 — helpers.** `_connected_headers` registers and connects; `_all_items` fetches up to 100 items.

**Lines 18–22 — category filter.** Every returned item has the requested category.

**Lines 25–29 — N/A priority filter.** Every returned item has `priority=None`.

**Lines 32–44 — bulk never GREEN.** For every item in Promotions/Newsletters/Spam/Suspected Phishing, priority is `None`.

**Lines 47–51 — unread filter.** Every item is unread.

**Lines 54–58 — search.** Searching “interview” returns at least one item and at least one subject contains it.

**Lines 61–67 — pagination metadata.** Page 1 with size 5 returns 5 items, the correct total, ceiling-divided total pages, and page 1.

**Lines 70–75 — priority sort.** The returned priority sequence is non-decreasing under RED/YELLOW/GREEN/None ordering.

**Lines 78–80 — unknown id.** Returns 404.

**Lines 83–87 — no body exposure.** The detail endpoint returns `body=""`.

---

## 26. `tests/test_classification.py` — 158 lines

**Lines 6–22 — helpers.** Connect and fetch; `_find` returns the first item matching all classification criteria or fails with a descriptive message.

**Lines 25–39 — override to bulk.** Overriding an Academic/RED email to Promotions returns 200, category Promotions, `priority=None`, `isManualOverride=True`, and `needsReview=False`.

**Lines 42–52 — priority-only override.** Changing only priority keeps the category and applies YELLOW.

**Lines 55–63 — invalid category.** Returns 422.

**Lines 66–79 — feedback.** Posting `verdict="incorrect"` returns that verdict and increments analytics `corrections` to 1.

**Lines 82–97 — reset demo.** After an override, `POST /emails/reset-demo` returns 204 and the detail reverts to the engine’s Academic/RED with `isManualOverride=False`.

**Lines 100–110 — reclassify.** Returns the same category/priority as the engine, no override, and classifier version `rules-1.0.0`.

**Lines 113–129 — reclassify preserves override.** After overriding to Promotions/GREEN, reclassify still returns Promotions with `priority=None`, `isManualOverride=True`, `needsReview=False`. The stored classification is refreshed but the override still wins.

**Lines 132–143 — reclassify ownership.** Another user gets 404.

**Lines 146–158 — override ownership.** Another user gets 404.

---

## 27. `tests/test_analytics.py` — 58 lines

**Lines 15–26 — summary totals.** Total, not-applicable, needs-review, each priority count, academic, and job/career all equal the corresponding `SEEDS` aggregates.

**Lines 29–32 — category counts.** The category-count values sum to the total.

**Lines 35–40 — deadlines.** The upcoming deadlines are sorted and at most six.

**Lines 43–50 — distributions.** Total matches seeds; both distributions sum to the total; priority order is RED/YELLOW/GREEN/N/A; category order equals `CATEGORIES`.

**Lines 53–58 — not connected.** An unconnected user sees total 0 and correction rate 0.0.

---

## 28. `tests/test_preferences.py` — 49 lines

**Lines 6–13 — defaults.** `defaultView="priority"`, `aiConsent=False`, `reviewThreshold=0.55`, `notifications.emailDigest=True`.

**Lines 16–31 — update and persist.** Patching consent, view, and threshold returns and persists the new values.

**Lines 34–45 — notifications.** Replacing the notifications object returns the supplied booleans. (This is a full replace, not a deep merge.)

**Lines 48–49 — auth required.** 401.

---

## 29. `tests/test_data.py` — 38 lines

**Lines 15–22 — export.** The export JSON contains the user’s email, a non-empty email list, and exactly one account.

**Lines 25–34 — delete all.** Delete returns 204; accounts list is empty; email total is 0; AI consent resets to `False`.

**Lines 37–38 — auth required.** Export and delete both 401.

---

## 30. `tests/test_health.py` — 15 lines

**Lines 4–9 — health.** `GET /api/v1/health` returns 200, `status="ok"`, `service="SmartMail AI"`.

**Lines 12–15 — root.** `GET /` returns 200 and a body containing `docs`.

---

## 31. `tests/test_isolation.py` — 42 lines

**Lines 6–11 — new user empty.** A fresh user sees zero emails until Gmail is connected.

**Lines 14–30 — cross-user isolation.** User A connects and sees mail; user B sees zero. User B gets 404 for A’s email id, while A gets 200.

**Lines 33–42 — account scoping.** A sees one account; B sees an empty list.

---

## 32. `tests/test_parity.py` — 109 lines

**Lines 1–8 — docstring.** The golden file is generated from the TypeScript engine; compare every shared field field-for-field; regenerate the golden whenever the TS rules change.

**Lines 10–19 — imports and fixtures path.** `json`, `Path`, `pytest`, the classifier, and the shared fixtures directory.

**Lines 21–30 — `PARITY_FIELDS`.** Maps each camelCase TS field to the Python attribute. This is the exact comparison surface.

**Lines 33–40 — module-scoped fixtures.** Load `classification-cases.json` and `classification-golden.json` once per module.

**Lines 43–59 — `_classify`.** Builds a `RuleInput` from a case, classifies at `receivedAt`, and returns the mapped camelCase dict.

**Lines 62–65 — case coverage.** The sorted case ids equal the sorted golden ids, so no case is silently skipped.

**Lines 68–79 — field equality.** For each case, compares the full dict (minus `id`) with the golden and prints expected/actual plus the regeneration command on divergence. This is the cross-language contract.

**Lines 82–85 — version lock.** The fixture is non-empty and the classifier version is `rules-1.0.0` in both the engine and the golden.

**Lines 88–109 — demo labels.** Loads the canonical fixture, asserts at least 50 emails and that `SEEDS` matches its length, then verifies every seed’s computed `(category, priority)` equals the fixture’s recorded `expected`. This guarantees the demo data and the engine agree.

---

## 33. `tests/test_validation_errors.py` — 78 lines

**Lines 1–7 — docstring.** Pydantic v2 includes `input`/`ctx` in errors; the global handler strips both so secrets are never reflected. These are regression tests for that guarantee.

**Lines 16–26 — `_assert_sanitized`.** Asserts 422, a non-empty `detail` list, that every item’s keys are a subset of `{type, loc, msg}`, that none of the supplied sensitive strings appear in the raw response, and that the literal `"input"` is absent.

**Lines 29–32 — long password.** A 300-character password is not echoed.

**Lines 35–39 — invalid email.** The submitted value is not echoed.

**Lines 42–48 — wrong type.** The numeric display name and the password attempt are not echoed.

**Lines 51–59 — OAuth callback.** A nested object supplied where a string is expected is not echoed, including its keys and values.

**Lines 62–69 — malformed JSON.** A truncated JSON body containing a password is not echoed.

**Lines 72–78 — usable feedback.** A plain invalid email still yields `error="validation_error"`, `loc=["body","email"]`, and a `msg` for the UI. Sanitization must not destroy usability.

---

## 34. `tests/test_client_ip.py` — 142 lines

**Lines 1–5 — docstring.** Forwarded headers must never be trusted from an untrusted peer, and rotating a spoofed header must not create fresh rate-limit buckets.

**Lines 7–17 — imports.** `ipaddress`, `pytest`, `TestClient`, `Request`, `resolve_client_ip`, `settings`, `app`.

**Lines 20–35 — `_request`.** Builds a minimal ASGI scope with an optional `X-Forwarded-For` header and a peer address, so the resolver can be tested without HTTP.

**Lines 38–39 — `_nets`.** Parses CIDR/IP strings into network objects.

**Lines 42–43 — no client.** Returns `"unknown"` even when a forwarded header exists.

**Lines 46–48 — direct client.** With no trusted proxies, the peer address is used and the header ignored.

**Lines 51–53 — untrusted peer.** A peer outside the trusted networks is not allowed to set the client via the header.

**Lines 56–58 — trusted peer.** A peer inside a trusted network yields the forwarded address.

**Lines 61–63 — trusted chain.** With `"203.0.113.250, 10.0.0.9"`, the rightmost untrusted hop (`203.0.113.250`) is chosen.

**Lines 66–68 — attacker prefix.** A value to the left of the real client is ignored; the resolver returns the real client.

**Lines 71–73 — malformed header.** Falls back to the peer.

**Lines 76–78 — empty trust list.** Disables forwarded trust entirely.

**Lines 81–90 — login hammer.** Constants for the login payload (limit 20) and a helper that sends N attempts with an optional header.

**Lines 93–98 — direct limiting.** Without proxies, 21 attempts from a fixed peer produce 429 only on the last one.

**Lines 101–111 — spoofed header cannot bypass.** Rotating `X-Forwarded-For` from a direct peer still hits 429, because the peer is the key.

**Lines 114–123 — trusted proxy keying.** With `trusted_proxies=127.0.0.1`, a fixed forwarded address hits 429 and the response has `Retry-After`.

**Lines 126–135 — separate buckets.** Distinct forwarded clients through a trusted proxy do not share a bucket (no 429).

**Lines 138–142 — malformed from trusted proxy.** Falls back to the peer, so the limit still applies.

---

## 35. `tests/test_datetime_utc.py` — 128 lines

**Lines 1–6 — docstring.** PostgreSQL returns aware datetimes for timezone-aware columns; SQLite returns naive ones. These tests exercise both so an aware/naive comparison cannot reappear.

**Lines 8–17 — imports.** datetime types; `pytest`; `as_utc`, `utcnow`; `SessionLocal`; `UserSession`; `auth_service`, `session_service`.

**Lines 20–21 — `_naive_utc`.** Returns a naive UTC datetime offset by minutes, simulating SQLite.

**Lines 24–27 — `_new_user`.** Opens a session and registers a user directly through the service (no HTTP).

**Lines 30–39 — `as_utc`.** `None` stays `None`; a naive value becomes UTC-aware; a `+02:00` aware value converts to the same UTC instant; the result’s `tzinfo` is `timezone.utc`.

**Lines 42–54 — session validity.** A 60-minute session is active; a `-1`-minute session is expired; an unknown id is inactive.

**Lines 57–76 — aware and naive expiry.** Mutates a stored session’s `expires_at` to aware past/future and naive past/future values, asserting each is rejected/accepted correctly.

**Lines 79–94 — reset single use.** Issues a token, completes the reset, then replays the same token and expects `ValueError`.

**Lines 97–116 — expired reset (parametrized).** Runs once with an aware past expiry and once with a naive past expiry; both must raise.

**Lines 119–128 — aware future expiry.** A future aware expiry is accepted.

---

## 36. `tests/test_production_config.py` — 200 lines

**Lines 1–5 — docstring.** The production startup guard must refuse unsafe config. Environment names are trimmed/lower-cased; unknown values are treated as production-like.

**Lines 7–13 — imports.** `asyncio`, `pytest`, `KNOWN_ENVIRONMENTS`, `Settings`.

**Lines 16–28 — `_prod_overrides`.** A fully safe production environment: production, demo off, a strong secret, a token key, Google credentials, rate limits on, and a PostgreSQL URL.

**Lines 31–43 — `_unsafe_overrides`.** Development-grade defaults: demo on, the dev secret, blank token key, blank Google credentials, and SQLite.

**Lines 46–50 — `_settings` / `_unsafe_settings`.** Build `Settings` with `_env_file=None` so the real `.env` cannot interfere; environment and overrides are applied.

**Lines 61–64 — safe production.** Boots with `environment="production"` and `demo_mode=False`.

**Lines 67–91 — each unsafe default.** Parameterized cases: demo mode on, dev secret, missing token key, rate limits off, default SQLite, missing Google. Each must raise `ValueError` matching “Unsafe production configuration” with the specific message, and the error must not contain secret values (`000000000000`, `client-secret`).

**Lines 94–101 — development defaults.** Development with demo mode and the dev secret boots with `demo_mode=True`.

**Lines 104–105 — known environments.** Exactly `{development, test, staging, production}`.

**Lines 108–118 — production spellings.** “production”, “Production”, “PRODUCTION”, whitespace-padded, and tab-padded all get production protections; the fully configured variant boots and normalizes to `production` with `is_production=True`.

**Lines 121–128 — staging spellings.** Unsafe staging raises; safe staging boots with `is_staging=True` and `production_like=True`.

**Lines 131–139 — unknown environments.** Typos (`prodution`), `qa`, `sandbox`, `preview`, and `""` all fail closed: unsafe config raises, safe config boots but is treated as production-like with debugging off.

**Lines 142–149 — development/test spellings.** All variants keep debug on, production-like off, and demo mode on.

**Lines 152–153 — normalization.** Whitespace and mixed case normalize to `production`.

**Lines 156–158 — malformed trusted proxies.** A non-IP value raises a `ValueError` mentioning `TRUSTED_PROXIES`.

**Lines 161–167 — valid proxies.** A CIDR, an IP, and an IPv6 CIDR parse into three networks.

**Lines 170–183 — `_run_lifespan`.** Imports the DB session and main modules, replaces `init_db` with a recorder, overrides the environment, runs the lifespan inside `asyncio.run`, and returns the recorded calls.

**Lines 186–196 — lifespan skips DB creation.** Production, staging, and an unknown typo each record no `init_db` call.

**Lines 198–200 — lifespan creates DB.** Development and test each record exactly `["init"]`.

---

## 37. `tests/test_ai.py` — 230 lines

**Lines 1–17 — imports and helpers.** `pytest`, `ValidationError`, config, AI types, the AI service module, and auth helpers.

**Lines 20–28 — `_connected_headers` / `_first_email_id`.** Register, connect demo mail, return headers; fetch the first email id.

**Lines 31–33 — `_enable_ai`.** Monkeypatches `ai_enabled=True` and `ai_provider="mock"`.

**Lines 40–49 — extra fields.** `AIAnalysisResult(..., extra="smuggled instructions")` raises `ValidationError`.

**Lines 52–60 — unknown category.** Raises.

**Lines 63–71 — out-of-range confidence.** 2.5 raises.

**Lines 74–86 — deterministic mock.** Returns an `AIAnalysisResult` with `provider="mock"`, and two runs with the same subject produce the same explanation.

**Lines 89–91 — unprovisioned provider.** `get_provider("anthropic")` raises `AIUnavailableError`.

**Lines 94–96 — default provider.** `None` and `"mock"` both return `MockAIProvider`.

**Lines 103–110 — status defaults.** AI off, provider `None`, consent required, not consented, rules authoritative.

**Lines 113–121 — status reflects settings.** After enabling AI and granting consent, status is enabled, provider mock, consented, consent version `1.0`.

**Lines 128–134 — consent required.** With AI enabled but no consent, analysis returns 403.

**Lines 137–143 — unavailable when disabled.** With consent but AI disabled, returns 409.

**Lines 146–165 — full mock flow.** Returns the email id, provider mock, `applied=False`, consensus true, `aiResult == rulesResult`, `recommended == aiResult`, and a category from the known set.

**Lines 168–177 — no mutation.** The stored classification before and after analysis is identical.

**Lines 180–212 — rules authoritative on disagreement.** Injects a `ConflictedProvider` that returns Spam. The response has `consensus=False`, `needsReview=True`, the AI result is Spam, the rules result is not, and `recommended` equals the rules category/priority with `needsReview=True`.

**Lines 215–219 — unknown email.** 404.

**Lines 222–230 — other user’s email.** 404 even with consent.

---

## 38. `tests/test_gmail_integration.py` — 640 lines

This is the largest test file: token encryption, OAuth helpers, mocked Google HTTP, Gmail metadata/pagination, the import service, and account-service wiring.

**Lines 1–17 — imports.** `json`, datetime, `httpx`, `pytest`, config, models, account/google services, token encryption, import service, Gmail client, auth helpers.

### Token encryption (24–72)

- **24–27 round trip:** ciphertext differs from plaintext and decrypts back.
- **30–32 garbage/None:** both return `None`.
- **35–37 fingerprint header:** ciphertext starts with `k` and contains `:`.
- **40–52 key rotation:** encrypt under the old active key, then set a new active key and keep the old in the ring; the old ciphertext still decrypts, and a fresh ciphertext decrypts under the new key.
- **55–62 legacy:** manually produces an unversioned Fernet ciphertext (no `k` header) and confirms it still decrypts.
- **65–72 unknown key:** encrypt under key A, switch active to key B with an empty ring; decryption returns `None` (reconnect signal, not silent fallback).

### OAuth state and URL (79–100)

- **79–81 round trip:** `sign_oauth_state` → `verify_oauth_state` returns the user id.
- **84–86 tamper:** appending a character invalidates the signature.
- **89–100 scope contract:** the URL points at Google’s consent endpoint; query contains the client id, `access_type=offline`, and the state; the scope list is exactly `gmail.readonly`; and no send/delete/modify/openid/email scope is present.

### Token exchange/refresh/profile (107–173)

- `_token_transport` (110–129) is a `MockTransport` that answers `/token` (distinguishing authorization-code vs refresh grants) and `/users/me/profile`, else 404.
- **132–135 exchange success:** returns `at-123`.
- **138–144 exchange error:** a 400 raises `OAuthError`.
- **147–150 refresh success:** returns the access token.
- **153–155 profile:** returns the configured email.
- **158–164 missing identity:** a 200 with `{}` raises “no usable email address”.
- **167–173 provider error:** a 500 raises with “500” in the message.

### Gmail metadata client (180–273)

- `_message_payload` (180–205) builds a realistic metadata payload with From/To/Subject/Date headers and a nested part.
- `_gmail_transport` (208–220) serves the message list and per-message metadata.
- **223–240 list + metadata:** one id, `complete=True`; metadata parses name/address, thread, subject, snippet, unread, no attachments, and an aware timestamp.
- **243–262 attachment detection:** a nested PDF filename makes `has_attachments=True`.
- **265–273 401:** raises with “401”.

### Pagination and cap (280–366)

- **280–302 next page token:** two pages concatenate to `["m1","m2","m3"]`, `complete=True`, and the second request carries `pageToken=tok-2`.
- **305–329 cap:** with `cap=3`, page 2 overshoots to 4 ids and returns `complete=False` without requesting page 3. This documents the deliberate page-level cap semantics.
- **332–342 empty page:** `[]`, complete.
- **345–353 429:** raises `GmailAccessError` with “429”.
- **356–366 non-advancing token:** raises with “non-advancing”.

### Import service (369–456)

- **369–385 partial import:** a cap of 2 adds 2 and reports `complete=False`; only 2 rows exist.
- **388–404 repeated ids:** `m1` appears on two pages but is stored once; `added=2`, complete.
- **407–422 mid-pagination 500:** the error propagates and **nothing is committed** (rows empty).
- **429–444 seed and classify:** two messages and two classifications, each with a category and version `rules-1.0.0`.
- **447–456 idempotent re-run:** first adds 1; second adds 0.

### Account-service wiring (463–640)

- Fixtures: `demo_account` creates a connected Gmail account with an encrypted `rt-123`; `user_row` registers a user via the service; `db_session` yields a `SessionLocal` bound to the cleaned schema.
- **497–533 OAuth round trip:** with Google configured and demo off, `/accounts/gmail/auth-url` returns a Google URL; the test extracts the state; `exchange_code` and `fetch_user_email` are monkeypatched; the callback returns a connected account with the expected address; listing shows exactly one Gmail account.
- **536–564 provider error:** `exchange_code` raises `OAuthError`; the callback returns a clean 400 whose detail contains the failure but **not** the authorization code.
- **567–587 partial sync honesty:** demo off, refresh and import monkeypatched to `{added:2, complete:False}`; `sync_account` returns status `partial`, mentions the cap, adds 2, and records one `partial` sync event with `added=2`.
- **590–604 rotated refresh token:** refresh returns a new `refresh_token`; after sync, decrypting the stored token yields `rt-ROTATED`.
- **607–611 unreadable token:** a garbage versioned ciphertext makes `sync_account` raise `ValueError` mentioning “decrypt”.
- **614–625 disconnect revocation:** revocation is called with `rt-123`, status becomes `disconnected`, and the stored credential is cleared.
- **628–640 revocation failure:** revocation raises `OAuthError`; disconnect still succeeds and the credential is kept intact (decrypts back to `rt-123`).

---

## What this part establishes

- The service layer is where the product lives: auth and session revocation, token encryption with key rotation, a narrowly scoped OAuth flow, a metadata-only idempotent Gmail import, deterministic classification, override/feedback semantics, analytics, and a consent-gated advisory AI path.
- Transactions and audit rows are owned by services and commit atomically; routes never contain domain logic.
- The migrations encode the privacy invariant (no body column), idempotency (unique message identity), one-row-per-owner constraints, and the session/reset additions. `compare_type=True` and SQLite batch mode keep autogenerate and DDL portable.
- The configuration files show the one concrete PostgreSQL gap: no driver is declared, even though the URL format is documented.
- The tests pin the contracts: sanitized errors, session revocation, cross-user isolation, aware/naive datetime handling, fail-closed production config, proxy-aware rate limiting, cross-language rule parity, metadata-only sync, honest partial-sync reporting, token rotation, and rules-authoritative AI.

Together with Part 1, every application file, migration, configuration file, and test file in `backend/` is covered.
