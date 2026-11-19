"""Password hashing and JWT access-token helpers.

Passwords are hashed with Argon2id. Sessions are stateless signed JWTs
(HS256); the web client sends them as ``Authorization: Bearer <token>``.
Because we do not rely on ambient cookie credentials, CSRF is not applicable
to this API surface.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHashError

from app.core.config import settings

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def create_access_token(
    subject: str,
    session_id: str,
    expires_minutes: int | None = None,
) -> str:
    """Issue a JWT bound to a server-side session (``jti``).

    ``session_id`` must reference an active ``UserSession`` row; ``decode`` +
    ``get_current_user`` enforce that the session is not revoked or expired, so
    logout / password change invalidate tokens immediately.
    """
    minutes = expires_minutes or settings.access_token_expire_minutes
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": subject,
        "jti": session_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any] | None:
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError:
        return None
