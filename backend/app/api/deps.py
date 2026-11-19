"""FastAPI dependencies: DB session + authenticated user."""

from __future__ import annotations

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.client_ip import resolve_client_ip
from app.core.config import settings
from app.core.ratelimit import limiter
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import User
from app.services import session_service

_bearer = HTTPBearer(auto_error=False)


def _too_many_requests(retry_after: int) -> HTTPException:
    """Build a fresh 429 so concurrent requests never share/mutate one instance."""
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="Too many requests. Please try again later.",
        headers={"Retry-After": str(retry_after)},
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    payload = decode_access_token(credentials.credentials)
    if not payload or "sub" not in payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")
    user = db.execute(select(User).where(User.id == payload["sub"])).scalar_one_or_none()
    if user is None or user.status != "active":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    session_id = payload.get("jti")
    if not isinstance(session_id, str) or not session_service.is_active(db, user.id, session_id):
        # Missing/unknown/revoked session: the token is no longer valid, even if
        # the JWT itself has not expired (logout / password change revoked it).
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")
    return user


def get_current_jti(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> str | None:
    """The ``jti`` (session id) of the current bearer token, if any."""
    if credentials is None or not credentials.credentials:
        return None
    payload = decode_access_token(credentials.credentials)
    if not payload:
        return None
    jti = payload.get("jti")
    return jti if isinstance(jti, str) else None


def rate_limited(
    scope: str,
    limit: int,
    window_seconds: int,
    *,
    authenticated: bool = False,
):
    """Return a FastAPI dependency enforcing a fixed-window rate limit.

    Anonymous scopes are keyed by client IP; authenticated scopes are keyed by
    user id (plus scope) so a single user cannot exhaust a shared bucket.
    Denied requests return a consistent 429 body with a ``Retry-After`` header.
    """
    if authenticated:

        def authenticated_dependency(
            request: Request,
            current: User = Depends(get_current_user),
        ) -> None:
            if not settings.rate_limit_enabled:
                return
            allowed, retry_after = limiter.allow(
                f"{scope}:{current.id}", limit, window_seconds
            )
            if not allowed:
                raise _too_many_requests(retry_after)

        return authenticated_dependency

    def anonymous_dependency(request: Request) -> None:
        if not settings.rate_limit_enabled:
            return
        # Only trust X-Forwarded-For behind configured proxies; otherwise the
        # direct peer address is used so a spoofed header cannot evade limits.
        client_ip = resolve_client_ip(request, settings.trusted_proxy_networks)
        allowed, retry_after = limiter.allow(f"{scope}:{client_ip}", limit, window_seconds)
        if not allowed:
            raise _too_many_requests(retry_after)

    return anonymous_dependency
