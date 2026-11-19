# 06 — Authentication and Sessions

## Summary

SmartMail AI uses **password authentication with Argon2id** and **stateless JWT access tokens bound to server-side sessions**. There are no cookies, so CSRF is not applicable to this API surface. Logout and password reset revoke sessions immediately by invalidating the `jti` lookup.

## Components

| Component | File | Role |
| --- | --- | --- |
| Password hashing | `app/core/security.py` | Argon2id via `argon2.PasswordHasher` |
| Password policy | `app/core/password_policy.py` | Length + character-class rules |
| JWT creation/decoding | `app/core/security.py` | HS256 with `sub`, `jti`, `iat`, `exp` |
| Session registry | `app/services/session_service.py` | Create/validate/revoke/list sessions |
| Auth orchestration | `app/services/auth_service.py` | Register, authenticate, reset, audit |
| Request dependency | `app/api/deps.py` | Bearer parsing, user/session validation |
| Routes | `app/api/routes/auth.py` | HTTP endpoints |

## Password policy

- Length: **10–200 characters** (enforced by Pydantic and the policy module).
- At least **3 of 4** classes: lowercase, uppercase, digit, symbol.
- Applied identically to registration and password-reset confirmation.
- Passwords are never logged and are stripped from 422 responses.

## JWT contract

```json
{
  "sub": "<user id>",
  "jti": "<user_sessions.id>",
  "iat": 1700000000,
  "exp": 1700000000
}
```

- Algorithm: `HS256` (`JWT_ALGORITHM`).
- Secret: `SECRET_KEY`; production-like environments require a strong, non-default value ≥ 32 characters.
- Default lifetime: `ACCESS_TOKEN_EXPIRE_MINUTES=720` (12 hours).
- There is **no** `iss` or `aud` claim on access tokens.
- There is no refresh token for the SmartMail API itself; clients re-login after expiry.

## Registration flow

```text
POST /auth/register
  → validate displayName/email/password
  → reject duplicate email (case-insensitive) with 409
  → hash password (Argon2id)
  → create User(auth_provider="password")
  → create default UserPreferences
  → audit auth.register
  → create UserSession (jti)
  → issue JWT
  → 201 { accessToken, tokenType, user }
```

## Login flow

```text
POST /auth/login
  → look up lowercased email
  → require user.status == "active"
  → verify Argon2id hash
  → on failure: audit auth.login_failed, 401 "Invalid credentials"
  → on success: audit auth.login, create session, issue JWT
```

Both unknown-user and wrong-password cases return the same 401 message.

## Demo login

`POST /auth/demo` creates or retrieves the fixed demo user (`demo.student@smartmail.demo`) and issues a token. It is available only when `DEMO_MODE=true`; otherwise `403`.

The demo user has `password_hash=None`, `auth_provider="google"`, and `is_demo=True`. It is not a real Google identity.

## Session model

Each issuance creates a `user_sessions` row:

| Field | Meaning |
| --- | --- |
| `id` | The JWT `jti` |
| `user_id` | Owner |
| `label` | First 255 chars of `User-Agent` |
| `created_at` | Issuance time |
| `expires_at` | Issuance + `ACCESS_TOKEN_EXPIRE_MINUTES` |
| `revoked_at` | NULL while active |

Every authenticated request runs `session_service.is_active(db, user.id, jti)`:

- Row must exist and belong to the user.
- `revoked_at` must be NULL.
- `expires_at` (normalized to aware UTC) must be in the future.

This makes revocation immediate even though the JWT itself is still cryptographically valid.

## Logout

`POST /auth/logout` revokes the current `jti`, writes an `auth.logout` audit event, and returns 204. The token cannot be reused.

## Session management

- `GET /auth/sessions` lists all sessions for the user, newest first, marking the current one.
- `DELETE /auth/sessions/{session_id}` revokes any owned session, including the current one.
- Revoking an unknown or foreign session returns 404.

## Password reset

### Request

`POST /auth/password-reset {"email":"..."}`

1. Looks up an active user with a password hash.
2. Generates `secrets.token_urlsafe(32)`.
3. Stores only `SHA-256(nonce)` in `users.password_reset_nonce_hash`.
4. Sets `password_reset_nonce_expires_at = now + 30 minutes`.
5. Always returns `202 {"status":"accepted"}` — no account enumeration.
6. In `development`/`test` only, returns `devResetToken` for local testing.

### Confirmation

`POST /auth/password-reset/confirm {"token":"...","password":"..."}`

1. Validates the new password against the policy.
2. Hashes the token and looks up the user.
3. Rejects invalid/expired tokens with 400.
4. Replaces the password hash.
5. **Consumes the nonce** (sets it to NULL).
6. **Revokes all sessions** for the user.
7. Issues a fresh session/token and returns it.

### Production gap

There is **no outbound email provider**. In production, the reset token is generated but cannot be delivered. The `devResetToken` is intentionally suppressed outside development/test, so the reset flow is not usable in production until email delivery is added.

## Authentication failures and auditing

Audited actions include:

- `auth.register`
- `auth.login`
- `auth.login_failed`
- `auth.logout`
- `auth.session_revoked`
- `auth.password_reset_requested`
- `auth.password_reset`

Audit rows store `user_id` (nullable), `action`, optional `target`, JSON `meta`, and timestamp.

## Security properties

| Property | Status |
| --- | --- |
| Password hashing | Argon2id (library defaults) |
| Token signing | HS256 with configurable secret |
| Token revocation | Immediate via session table |
| Password reset single-use | Yes (nonce hash cleared) |
| Session fixation resistance | New session per login |
| CSRF | Not applicable (no cookie auth) |
| Account enumeration on login | Mitigated (same 401 message) |
| Account enumeration on reset | Mitigated (always 202) |
| Brute-force mitigation | Rate limits only; no lockout/backoff |
| MFA | Not implemented |
| Email verification | Not implemented |
| Token rotation | Not implemented |
| Token storage on client | `localStorage` (XSS-exposed) |
| Password history | Not implemented |
| Compromised-password checks | Not implemented |

## Known limitations

- No email verification means anyone can register with an address they do not control.
- No account lockout beyond rate limiting.
- No MFA.
- Access tokens are long-lived (12 hours) and cannot be refreshed without re-login.
- No `iss`/`aud` on access tokens.
- `google_sub` exists but is not populated by the Gmail OAuth flow; there is no real Google sign-in.
- The web client stores the bearer token in `localStorage`, which is readable by any successful XSS.
