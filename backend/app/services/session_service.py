"""Server-side session registry bound to the ``jti`` claim of access tokens.

A session row is created at issuance (login / register / demo login). Logout
revokes the single session, password change revokes them all, and every
authenticated request verifies the token's ``jti`` against this table — so
revoking a session invalidates its JWT immediately, without waiting for expiry.
"""

from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.time import as_utc, utcnow
from app.models import UserSession


def new_session(
    db: Session,
    user_id: str,
    label: str = "",
    expires_minutes: int | None = None,
) -> UserSession:
    """Create an active session; returns the session (whose id becomes ``jti``)."""
    minutes = expires_minutes or settings.access_token_expire_minutes
    session = UserSession(
        id=str(uuid4()),
        user_id=user_id,
        label=label[:255],
        expires_at=utcnow() + timedelta(minutes=minutes),
    )
    db.add(session)
    db.flush()
    return session


def is_active(db: Session, user_id: str, session_id: str) -> bool:
    row = db.execute(
        select(UserSession).where(
            UserSession.id == session_id, UserSession.user_id == user_id
        )
    ).scalar_one_or_none()
    if row is None or row.revoked_at is not None:
        return False
    # SQLite returns naive datetimes, PostgreSQL returns aware ones; normalize
    # both to aware UTC before comparing against the current time.
    expires_at = as_utc(row.expires_at)
    return expires_at is not None and expires_at > utcnow()


def revoke(db: Session, user_id: str, session_id: str | None) -> bool:
    if not session_id:
        return False
    row = db.execute(
        select(UserSession).where(
            UserSession.id == session_id, UserSession.user_id == user_id
        )
    ).scalar_one_or_none()
    if row is None or row.revoked_at is not None:
        return False
    row.revoked_at = utcnow()
    return True


def revoke_all(db: Session, user_id: str) -> int:
    rows = db.execute(
        select(UserSession).where(
            UserSession.user_id == user_id, UserSession.revoked_at.is_(None)
        )
    ).scalars().all()
    now = utcnow()
    for row in rows:
        row.revoked_at = now
    return len(rows)


def list_sessions(db: Session, user_id: str) -> list[UserSession]:
    return list(
        db.execute(
            select(UserSession)
            .where(UserSession.user_id == user_id)
            .order_by(UserSession.created_at.desc())
        ).scalars().all()
    )