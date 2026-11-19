"""Single-use OAuth state nonces.

A signed JWT proves which user started the OAuth flow, but it remains valid for
its whole TTL and could therefore be replayed with a captured authorization
code. Every state is additionally recorded in ``oauth_states`` and consumed
exactly once, atomically, at the callback.
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.time import as_utc, utcnow
from app.models import OAuthState
from app.services import google_oauth

_PROVIDER = "gmail"


def issue(db: Session, user_id: str, provider: str = _PROVIDER) -> str:
    """Create a one-time state row and return the signed ``state`` value."""
    now = utcnow()
    ttl = settings.google_oauth_state_ttl_minutes or google_oauth.STATE_TTL_MINUTES
    row = OAuthState(
        user_id=user_id,
        provider=provider,
        expires_at=now + timedelta(minutes=ttl),
    )
    db.add(row)
    db.flush()
    state = google_oauth.sign_oauth_state(user_id, jti=row.id)
    db.commit()
    return state


def consume(db: Session, state: str, user_id: str, provider: str = _PROVIDER) -> None:
    """Atomically burn ``state``; raise ``ValueError`` if it is not usable.

    The signed claims are checked first (signature, audience, expiry, owner),
    then the matching row is marked used with a conditional UPDATE so two
    concurrent callbacks cannot both succeed.
    """
    claims = google_oauth.decode_oauth_state(state)
    if claims is None or claims.get("sub") != user_id:
        raise ValueError("Invalid or expired OAuth state")
    jti = claims.get("jti")
    if not isinstance(jti, str) or not jti:
        raise ValueError("Invalid or expired OAuth state")

    row = db.execute(select(OAuthState).where(OAuthState.id == jti)).scalar_one_or_none()
    now = utcnow()
    expires_at = as_utc(row.expires_at) if row is not None else None
    if (
        row is None
        or row.user_id != user_id
        or row.provider != provider
        or expires_at is None
        or expires_at <= now
    ):
        raise ValueError("Invalid or expired OAuth state")
    if row.used_at is not None:
        raise ValueError("OAuth state has already been used")

    result = db.execute(
        update(OAuthState)
        .where(OAuthState.id == jti, OAuthState.used_at.is_(None))
        .values(used_at=now)
    )
    if result.rowcount != 1:
        db.rollback()
        raise ValueError("OAuth state has already been used")
    db.commit()
