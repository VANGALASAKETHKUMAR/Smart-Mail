"""Google OAuth 2.0 for Gmail (read-only).

Uses the authorization-code flow with a stateless signed ``state`` value;
obtained refresh tokens are stored encrypted (see token_encryption.py) and the
access token is refreshed on demand. All requests go through ``httpx`` so no
heavy Google SDK dependency is needed and tests can inject a mock transport.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt
from jwt import PyJWTError

from app.core.config import settings

_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
# Revoke a refresh token server-side (best-effort on disconnect).
_REVOKE_ENDPOINT = "https://oauth2.googleapis.com/revoke"
# Identity comes from the Gmail profile endpoint rather than OpenID userinfo,
# so only the read-only `gmail.readonly` scope is ever requested (no `openid`
# or `email` scope needed).
_GMAIL_PROFILE_ENDPOINT = "https://gmail.googleapis.com/gmail/v1/users/me/profile"

STATE_TTL_MINUTES = 10
STATE_AUDIENCE = "smartmail-gmail-oauth"


class OAuthError(RuntimeError):
    """Raised when Google rejects a token request.

    ``status_code``/``error_code`` preserve the provider's verdict so callers
    can distinguish a dead credential (``invalid_grant``) from a transient
    network or server problem. ``retryable`` is true only for the latter.
    """

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error_code: str | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.retryable = retryable

    @property
    def invalid_grant(self) -> bool:
        """The refresh token/code is expired, revoked or otherwise unusable."""
        return self.error_code in {"invalid_grant", "unauthorized_client"} or (
            self.status_code == 400 and "invalid_grant" in str(self)
        )


def _error_details(response: httpx.Response) -> tuple[str | None, str | None]:
    """Best-effort ``(status, error_code)`` from a Google error body."""
    try:
        body = response.json()
    except ValueError:
        return None, None
    if not isinstance(body, dict):
        return None, None
    code = body.get("error")
    if isinstance(code, str):
        return None, code
    if isinstance(code, dict):
        status = code.get("status") if isinstance(code.get("status"), str) else None
        value = code.get("message") if isinstance(code.get("message"), str) else None
        return status, value
    return None, None


def build_auth_url(state: str, login_hint: str | None = None) -> str:
    """Consent URL requesting the narrowest useful permission.

    Only ``gmail.readonly`` is ever requested — never send/delete/modify
    scopes. The mailbox identity (``emailAddress``) is resolved afterwards from
    the Gmail profile endpoint using the very same access token.
    """
    params: dict[str, str] = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": settings.gmail_readonly_scope,
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    if login_hint:
        params["login_hint"] = login_hint
    return f"{_AUTH_ENDPOINT}?{urlencode(params)}"


def sign_oauth_state(user_id: str, jti: str | None = None) -> str:
    """Sign a short-lived state JWT.

    ``jti`` links the token to the single-use ``oauth_states`` row that makes
    replay protection possible. It is optional only so callers that merely need
    a signed value (and tests) keep working; the real flow always supplies it.
    """
    now = datetime.now(timezone.utc)
    ttl = settings.google_oauth_state_ttl_minutes or STATE_TTL_MINUTES
    payload: dict[str, Any] = {
        "sub": user_id,
        "aud": STATE_AUDIENCE,
        "iat": int(now.timestamp()),
        "nbf": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ttl)).timestamp()),
    }
    if jti:
        payload["jti"] = jti
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_oauth_state(state: str) -> dict[str, Any] | None:
    """Return verified state claims, or ``None`` when invalid/expired."""
    try:
        payload = jwt.decode(
            state,
            settings.secret_key,
            algorithms=[settings.jwt_algorithm],
            audience=STATE_AUDIENCE,
        )
    except PyJWTError:
        return None
    return payload if isinstance(payload, dict) else None


def verify_oauth_state(state: str) -> str | None:
    """Return the user id from the OAuth state, or None if invalid/expired."""
    payload = decode_oauth_state(state)
    if payload is None:
        return None
    return payload.get("sub") if isinstance(payload.get("sub"), str) else None


def exchange_code(code: str, client: httpx.Client | None = None) -> dict:
    """Exchange the authorization code for a token response."""
    owner = client or httpx.Client(timeout=15)
    owns = client is None
    try:
        response = owner.post(
            _TOKEN_ENDPOINT,
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": settings.google_redirect_uri,
                "grant_type": "authorization_code",
            },
        )
    except httpx.HTTPError as exc:
        raise OAuthError(
            "Token exchange failed: Google is unreachable; please retry.",
            retryable=True,
        ) from exc
    finally:
        if owns:
            owner.close()
    if response.status_code != 200:
        _status, error_code = _error_details(response)
        raise OAuthError(
            f"Token exchange failed: HTTP {response.status_code}",
            status_code=response.status_code,
            error_code=error_code,
        )
    try:
        body = response.json()
    except ValueError as exc:
        raise OAuthError("Token exchange returned a malformed response") from exc
    if not isinstance(body, dict):
        raise OAuthError("Token exchange returned a malformed response")
    if not isinstance(body.get("refresh_token"), str) or not body.get("refresh_token"):
        raise OAuthError("Token exchange returned no usable credentials")
    if not isinstance(body.get("access_token"), str) or not body.get("access_token"):
        raise OAuthError("Token exchange returned no usable credentials")
    return body


def refresh_access_token(
    refresh_token: str,
    client: httpx.Client | None = None,
) -> dict:
    """Get a fresh access token (read-only Gmail requires OAuth credentials).

    Google may also return a **rotated** refresh token in the response; the
    caller is responsible for persisting it (see
    ``account_service.get_valid_access_token``) so the stored credential stays
    valid after rotation.
    """
    owner = client or httpx.Client(timeout=15)
    owns = client is None
    try:
        response = owner.post(
            _TOKEN_ENDPOINT,
            data={
                "refresh_token": refresh_token,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "grant_type": "refresh_token",
            },
        )
    except httpx.HTTPError as exc:
        raise OAuthError(
            "Token refresh failed: Google is unreachable; please retry.",
            retryable=True,
        ) from exc
    finally:
        if owns:
            owner.close()
    if response.status_code != 200:
        _status, error_code = _error_details(response)
        raise OAuthError(
            f"Token refresh failed: HTTP {response.status_code}",
            status_code=response.status_code,
            error_code=error_code,
        )
    try:
        body = response.json()
    except ValueError as exc:
        raise OAuthError("Token refresh returned a malformed response") from exc
    if not isinstance(body, dict):
        raise OAuthError("Token refresh returned a malformed response")
    if not isinstance(body.get("access_token"), str) or not body.get("access_token"):
        raise OAuthError("Token refresh returned no access token")
    return body


def revoke_token(refresh_token: str, client: httpx.Client | None = None) -> None:
    """Revoke a refresh token at the provider (best-effort).

    Raises :class:`OAuthError` on failure; callers must not let a revocation
    failure break a user-facing disconnect.
    """
    owner = client or httpx.Client(timeout=15)
    owns = client is None
    try:
        response = owner.post(_REVOKE_ENDPOINT, params={"token": refresh_token})
    except httpx.HTTPError as exc:
        raise OAuthError(
            "Token revocation failed: Google is unreachable.",
            retryable=True,
        ) from exc
    finally:
        if owns:
            owner.close()
    if response.status_code != 200:
        raise OAuthError(
            f"Token revocation failed: HTTP {response.status_code}",
            status_code=response.status_code,
        )


def fetch_user_email(access_token: str, client: httpx.Client | None = None) -> str:
    """Resolve the signed-in Gmail address from the Gmail profile endpoint.

    Uses only the read-only access token (no extra OpenID scopes). The profile
    endpoint is authoritative for the mailbox owner, so a missing or malformed
    address is treated as a provider error rather than trusted blindly.
    """
    owner = client or httpx.Client(timeout=15)
    owns = client is None
    try:
        response = owner.get(
            _GMAIL_PROFILE_ENDPOINT,
            headers={"Authorization": f"Bearer {access_token}"},
        )
    except httpx.HTTPError as exc:
        raise OAuthError(
            "Userinfo failed: Google is unreachable; please retry.",
            retryable=True,
        ) from exc
    finally:
        if owns:
            owner.close()
    if response.status_code != 200:
        raise OAuthError(
            f"Userinfo failed: HTTP {response.status_code}",
            status_code=response.status_code,
        )
    try:
        body = response.json()
    except ValueError as exc:
        raise OAuthError("Gmail profile returned a malformed response") from exc
    email = body.get("emailAddress") if isinstance(body, dict) else None
    if not isinstance(email, str) or not email.strip():
        raise OAuthError("Gmail profile returned no usable email address")
    return email.strip()