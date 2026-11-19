"""D1: timezone normalization at the database boundary.

PostgreSQL returns timezone-aware datetimes for ``DateTime(timezone=True)``
columns; SQLite returns naive ones. These tests exercise both shapes so an
aware/naive comparison can never reappear in session or password-reset expiry.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.core.time import as_utc, utcnow
from app.db.session import SessionLocal
from app.models import UserSession
from app.services import auth_service, session_service


def _naive_utc(offset_minutes: int) -> datetime:
    return (datetime.now(timezone.utc) + timedelta(minutes=offset_minutes)).replace(tzinfo=None)


def _new_user(email: str):
    db = SessionLocal()
    user = auth_service.register_user(db, "DT", email, "Password123!")
    return db, user


def test_as_utc_normalizes_naive_and_aware():
    naive = datetime(2026, 1, 2, 3, 4, 5)
    aware_utc = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
    aware_plus_two = datetime(2026, 1, 2, 5, 4, 5, tzinfo=timezone(timedelta(hours=2)))

    assert as_utc(None) is None
    assert as_utc(naive) == aware_utc
    assert as_utc(naive).tzinfo is timezone.utc
    assert as_utc(aware_plus_two) == aware_utc
    assert as_utc(aware_utc).tzinfo is timezone.utc


def test_is_active_rejects_expired_session_and_accepts_valid_one():
    db, user = _new_user("dt-session@example.com")
    try:
        valid = session_service.new_session(db, user.id, expires_minutes=60)
        expired = session_service.new_session(db, user.id, expires_minutes=-1)
        db.commit()

        assert session_service.is_active(db, user.id, valid.id) is True
        assert session_service.is_active(db, user.id, expired.id) is False
        # An unknown session id is rejected.
        assert session_service.is_active(db, user.id, "does-not-exist") is False
    finally:
        db.close()


def test_session_expiry_handles_aware_and_naive_db_values():
    db, user = _new_user("dt-session-boundary@example.com")
    try:
        session = session_service.new_session(db, user.id, expires_minutes=60)
        db.commit()

        row = db.get(UserSession, session.id)
        # PostgreSQL shape: timezone-aware past value must be rejected.
        row.expires_at = utcnow() - timedelta(minutes=1)
        assert session_service.is_active(db, user.id, session.id) is False
        # PostgreSQL shape: aware future value is accepted.
        row.expires_at = utcnow() + timedelta(minutes=5)
        assert session_service.is_active(db, user.id, session.id) is True
        # SQLite shape: naive UTC values are handled the same way.
        row.expires_at = _naive_utc(-1)
        assert session_service.is_active(db, user.id, session.id) is False
        row.expires_at = _naive_utc(5)
        assert session_service.is_active(db, user.id, session.id) is True
    finally:
        db.close()


def test_reset_token_valid_then_single_use():
    db, user = _new_user("dt-reset@example.com")
    try:
        token = auth_service.issue_password_reset(db, user.email, 30)
        db.commit()
        assert token

        reset_user = auth_service.complete_password_reset(db, token, "NewPassword123!")
        db.commit()
        assert reset_user.id == user.id

        # Single-use: replaying the consumed token is rejected.
        with pytest.raises(ValueError):
            auth_service.complete_password_reset(db, token, "AnotherPassword123!")
    finally:
        db.close()


@pytest.mark.parametrize(
    "expired_at",
    [
        utcnow() - timedelta(minutes=1),  # aware (PostgreSQL shape)
        _naive_utc(-1),  # naive (SQLite shape)
    ],
    ids=["aware", "naive"],
)
def test_reset_token_rejected_when_expired(expired_at):
    db, user = _new_user(f"dt-reset-expired-{expired_at.tzinfo is None}@example.com")
    try:
        token = auth_service.issue_password_reset(db, user.email, 30)
        db.commit()
        assert token

        user.password_reset_nonce_expires_at = expired_at
        with pytest.raises(ValueError):
            auth_service.complete_password_reset(db, token, "NewPassword123!")
    finally:
        db.close()


def test_reset_token_accepted_with_aware_future_expiry():
    db, user = _new_user("dt-reset-aware@example.com")
    try:
        token = auth_service.issue_password_reset(db, user.email, 30)
        db.commit()
        user.password_reset_nonce_expires_at = utcnow() + timedelta(minutes=30)
        auth_service.complete_password_reset(db, token, "NewPassword123!")
        db.commit()
    finally:
        db.close()
