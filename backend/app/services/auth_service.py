"""Authentication + user provisioning."""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.password_policy import validate_password
from app.core.security import hash_password, verify_password
from app.core.time import as_utc, utcnow
from app.models import AuditEvent, User
from app.models.engagement import UserPreferences
from app.services import session_service

DEMO_USER_EMAIL = "demo.student@smartmail.demo"


class EmailAlreadyRegisteredError(Exception):
    pass


def ensure_preferences(db: Session, user: User) -> UserPreferences:
    if user.preferences is None:
        prefs = UserPreferences(user_id=user.id)
        db.add(prefs)
        db.flush()
        return prefs
    return user.preferences


def register_user(db: Session, display_name: str, email: str, password: str) -> User:
    existing = db.execute(select(User).where(User.email == email.lower())).scalar_one_or_none()
    if existing is not None:
        raise EmailAlreadyRegisteredError(email)
    user = User(
        display_name=display_name,
        email=email.lower(),
        password_hash=hash_password(password),
        auth_provider="password",
    )
    db.add(user)
    db.flush()
    ensure_preferences(db, user)
    record_audit(db, user.id, "auth.register", target=user.email)
    db.commit()
    db.refresh(user)
    return user


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = db.execute(select(User).where(User.email == email.lower())).scalar_one_or_none()
    if user is None or user.status != "active":
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


def get_or_create_demo_user(db: Session) -> User:
    user = db.execute(select(User).where(User.email == DEMO_USER_EMAIL)).scalar_one_or_none()
    if user is None:
        user = User(
            display_name="Demo Student",
            email=DEMO_USER_EMAIL,
            password_hash=None,
            auth_provider="google",
            is_demo=True,
        )
        db.add(user)
        db.flush()
        ensure_preferences(db, user)
        db.commit()
        db.refresh(user)
    return user


def issue_password_reset(db: Session, email: str, ttl_minutes: int) -> str | None:
    """Generate a single-use reset nonce for ``email``.

    Returns ``None`` for unknown, inactive, or passwordless (Google/demo)
    accounts so callers can always answer without revealing which case applied.
    The plaintext nonce is returned here; only its SHA-256 hash is stored.
    """
    user = db.execute(select(User).where(User.email == email.lower())).scalar_one_or_none()
    if user is None or user.status != "active" or user.password_hash is None:
        return None
    nonce = secrets.token_urlsafe(32)
    user.password_reset_nonce_hash = hashlib.sha256(nonce.encode()).hexdigest()
    user.password_reset_nonce_expires_at = utcnow() + timedelta(minutes=ttl_minutes)
    return nonce


def complete_password_reset(db: Session, token: str, new_password: str) -> User:
    """Validate the reset token, set the new password, revoke all sessions.

    Raises ``ValueError`` for a bad/expired token or a weak password.
    """
    validate_password(new_password)
    if not token:
        raise ValueError("Reset token is required")
    nonce_hash = hashlib.sha256(token.encode()).hexdigest()
    user = db.execute(
        select(User).where(User.password_reset_nonce_hash == nonce_hash)
    ).scalar_one_or_none()
    if user is None or user.status != "active":
        raise ValueError("Invalid or expired reset token")
    # SQLite returns naive datetimes, PostgreSQL aware ones: normalize both.
    expires_at = as_utc(user.password_reset_nonce_expires_at)
    if expires_at is None or expires_at < utcnow():
        raise ValueError("Invalid or expired reset token")
    user.password_hash = hash_password(new_password)
    # Single-use: consume the nonce even though we already validated it.
    user.password_reset_nonce_hash = None
    user.password_reset_nonce_expires_at = None
    db.flush()
    session_service.revoke_all(db, user.id)
    return user


def record_audit(
    db: Session,
    user_id: str | None,
    action: str,
    target: str | None = None,
    meta: dict | None = None,
) -> None:
    db.add(AuditEvent(user_id=user_id, action=action, target=target, meta=meta or {}))
