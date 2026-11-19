"""Authentication routes.

Stateless JWTs bound to server-side sessions (``jti``). Logout revokes the
current session; password change revokes every session for the account.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_jti, get_current_user, rate_limited
from app.core.config import settings
from app.core.security import create_access_token
from app.db.session import get_db
from app.models import User
from app.schemas.auth import (
    LoginIn,
    PasswordResetConfirmIn,
    PasswordResetIn,
    RegisterIn,
    TokenOut,
    UserOut,
)
from app.services import auth_service, serializers, session_service
from app.services.auth_service import EmailAlreadyRegisteredError

router = APIRouter(prefix="/auth", tags=["auth"])


def _client_label(request: Request) -> str:
    return (request.headers.get("user-agent") or "")[:255]


def _token_response(db: Session, user: User, request: Request) -> dict:
    session = session_service.new_session(db, user.id, label=_client_label(request))
    # Each request gets its own DB transaction (get_db closes without committing),
    # so persist the session row now — it must survive to the next request.
    db.commit()
    return {
        "accessToken": create_access_token(user.id, session.id),
        "tokenType": "bearer",
        "user": serializers.user_out(user),
    }


def _session_out(session, current_id: str | None) -> dict:  # noqa: ANN001
    return {
        "id": session.id,
        "label": session.label,
        "createdAt": serializers.iso(session.created_at),
        "expiresAt": serializers.iso(session.expires_at),
        "revokedAt": serializers.iso(session.revoked_at),
        "current": session.id == current_id,
    }


@router.post("/register", response_model=TokenOut, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterIn,
    request: Request,
    db: Session = Depends(get_db),
    _: None = Depends(rate_limited("register", 10, 3600)),
) -> dict:
    try:
        user = auth_service.register_user(db, payload.display_name, payload.email, payload.password)
    except EmailAlreadyRegisteredError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
    return _token_response(db, user, request)


@router.post("/login", response_model=TokenOut)
def login(
    payload: LoginIn,
    request: Request,
    db: Session = Depends(get_db),
    _: None = Depends(rate_limited("login", 20, 300)),
) -> dict:
    user = auth_service.authenticate(db, payload.email, payload.password)
    if user is None:
        auth_service.record_audit(db, None, "auth.login_failed", target=payload.email)
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    auth_service.record_audit(db, user.id, "auth.login", target=user.email)
    db.commit()
    return _token_response(db, user, request)


@router.post("/demo", response_model=TokenOut)
def demo_login(
    request: Request,
    db: Session = Depends(get_db),
    _: None = Depends(rate_limited("demo-login", 20, 300)),
) -> dict:
    """Convenience login for the seeded demo user (no password)."""
    if not settings.demo_mode:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Demo mode disabled")
    user = auth_service.get_or_create_demo_user(db)
    return _token_response(db, user, request)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def logout(
    request: Request,
    current: User = Depends(get_current_user),
    jti: str | None = Depends(get_current_jti),
    db: Session = Depends(get_db),
) -> Response:
    # Revoke the server-side session so the JWT stops working immediately,
    # even though the token itself has not expired.
    if jti:
        session_service.revoke(db, current.id, jti)
    auth_service.record_audit(db, current.id, "auth.logout")
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/sessions")
def list_sessions(
    current: User = Depends(get_current_user),
    jti: str | None = Depends(get_current_jti),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Current device sessions (clear identifiers + revocation below)."""
    return [_session_out(s, jti) for s in session_service.list_sessions(db, current.id)]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def revoke_session(
    session_id: str,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Revoke one device session (including the current one)."""
    if not session_service.revoke(db, current.id, session_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    auth_service.record_audit(db, current.id, "auth.session_revoked", target=session_id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserOut)
def me(current: User = Depends(get_current_user)) -> dict:
    return serializers.user_out(current)


@router.post("/password-reset", status_code=status.HTTP_202_ACCEPTED)
def password_reset(
    payload: PasswordResetIn,
    request: Request,
    db: Session = Depends(get_db),
    _: None = Depends(rate_limited("password-reset", 5, 3600)),
) -> dict:
    """Request a password reset. Always 202 (no enumeration).

    A real deployment sends the single-use token out-of-band (email). There is
    no mail provider in this phase, so in development/test the token is
    returned inline as ``devResetToken`` to let the flow be exercised locally.
    Production never returns it.
    """
    token = auth_service.issue_password_reset(
        db, payload.email, settings.password_reset_token_ttl_minutes
    )
    auth_service.record_audit(db, None, "auth.password_reset_requested", target=payload.email)
    db.commit()
    result: dict = {"status": "accepted"}
    if settings.is_debug and token:
        result["devResetToken"] = token
    return result


@router.post("/password-reset/confirm", response_model=TokenOut)
def password_reset_confirm(
    payload: PasswordResetConfirmIn,
    request: Request,
    db: Session = Depends(get_db),
    _: None = Depends(rate_limited("password-reset-confirm", 5, 3600)),
) -> dict:
    """Finish a password reset: validate token, set new password, log back in.

    All existing sessions for the account are revoked before issuing a fresh
    token, so the reset also invalidates any device that was signed in.
    """
    try:
        user = auth_service.complete_password_reset(db, payload.token, payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    auth_service.record_audit(db, user.id, "auth.password_reset", target=user.email)
    db.commit()
    return _token_response(db, user, request)