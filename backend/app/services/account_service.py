"""Mailbox account lifecycle: connect (demo seed / real Gmail OAuth),
disconnect, sync."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.time import as_utc
from app.models import Classification, EmailAccount, EmailMessage, SyncEvent, User
from app.services import auth_service, google_oauth, oauth_state_service
from app.services.demo_data import (
    DEMO_ACCOUNT_ADDRESS,
    GMAIL_SCOPES,
    build_seed_messages,
)
from app.services.gmail_client import GmailAccessError, GmailClient
from app.services.import_service import new_gmail_messages
from app.services.token_encryption import decrypt_token, encrypt_token


def list_accounts(db: Session, user_id: str) -> list[EmailAccount]:
    stmt = select(EmailAccount).where(EmailAccount.user_id == user_id).order_by(EmailAccount.created_at)
    return list(db.execute(stmt).scalars().all())


def get_account(db: Session, user_id: str, account_id: str) -> EmailAccount | None:
    stmt = select(EmailAccount).where(
        EmailAccount.id == account_id, EmailAccount.user_id == user_id
    )
    return db.execute(stmt).scalar_one_or_none()


def connect_gmail(db: Session, user: User) -> EmailAccount:
    """Connect a Gmail account.

    In demo mode this provisions the fictional demo mailbox immediately. With
    real credentials the OAuth flow must complete first — ``complete_gmail_oauth``
    creates the account; callers of ``connect_gmail`` should redirect to the
    authorization URL instead when Google is configured.
    """
    if not settings.demo_mode and settings.google_configured:
        raise RuntimeError("Real Gmail accounts must connect through the OAuth flow")

    if settings.demo_mode:
        account = _get_or_create_demo_account(db, user)
        if account.status != "connected":
            account.status = "connected"
        account.last_synced_at = datetime.now(timezone.utc)
        _seed_emails(db, account)
        auth_service.record_audit(db, user.id, "account.connect", target=account.id)
        db.commit()
        db.refresh(account)
        return account

    raise RuntimeError("Gmail is not configured; set GOOGLE_CLIENT_ID/SECRET")


def get_gmail_auth_url(db: Session, user: User) -> str:
    """Start the OAuth dance (used when Google is configured, not demo mode)."""
    if not settings.google_configured:
        raise RuntimeError("Gmail is not configured")
    state = oauth_state_service.issue(db, user.id)
    return google_oauth.build_auth_url(state)


def complete_gmail_oauth(db: Session, user: User, code: str, state: str) -> EmailAccount:
    """Finish OAuth: consume the one-time state, exchange the code, upsert."""
    oauth_state_service.consume(db, state, user.id)

    tokens = google_oauth.exchange_code(code)
    access_token = tokens.get("access_token")
    if not isinstance(access_token, str) or not access_token:
        raise google_oauth.OAuthError("Token exchange returned no usable credentials")
    email = google_oauth.fetch_user_email(access_token)

    account = db.execute(
        select(EmailAccount).where(
            EmailAccount.user_id == user.id,
            EmailAccount.provider == "gmail",
            EmailAccount.provider_account_id == email,
        )
    ).scalar_one_or_none()

    if account is None:
        account = EmailAccount(
            user_id=user.id,
            provider="gmail",
            provider_account_id=email,
            status="connected",
            granted_scopes=list(GMAIL_SCOPES),
        )
        db.add(account)
    else:
        account.status = "connected"
        account.granted_scopes = list(GMAIL_SCOPES)
    _apply_token_response(account, tokens)
    account.last_synced_at = datetime.now(timezone.utc)

    auth_service.record_audit(
        db, user.id, "account.connect",
        target=account.id,
        meta={"provider": "gmail", "oauth": True},
    )
    db.commit()
    db.refresh(account)
    return account


def _apply_token_response(account: EmailAccount, tokens: dict) -> bool:
    """Persist an access token (encrypted) and its expiry.

    Returns ``True`` when the response also rotated the refresh token. Google's
    ``expires_in`` is honored; a missing/invalid value falls back to one hour,
    which is the documented default for installed-app OAuth tokens.
    """
    access = tokens.get("access_token")
    if not isinstance(access, str) or not access:
        raise google_oauth.OAuthError("Token response returned no access token")
    try:
        expires_in = int(tokens.get("expires_in", 3600))
    except (TypeError, ValueError):
        expires_in = 3600
    if expires_in <= 0:
        expires_in = 3600
    account.encrypted_access_token = encrypt_token(access)
    account.access_token_expires_at = datetime.now(timezone.utc) + timedelta(
        seconds=expires_in
    )

    rotated = tokens.get("refresh_token")
    if isinstance(rotated, str) and rotated:
        account.encrypted_refresh_token = encrypt_token(rotated)
        return True
    return False


def _mark_credentials_revoked(db: Session, account: EmailAccount) -> None:
    """The provider says the credential is dead: drop it and require reconnect."""
    # Discard any partial import from the failed run before recording the state.
    db.rollback()
    account.status = "revoked"
    account.encrypted_refresh_token = None
    account.encrypted_access_token = None
    account.access_token_expires_at = None
    db.commit()


def get_valid_access_token(db: Session, account: EmailAccount) -> str:
    """Return a usable Gmail access token, refreshing only when necessary.

    Cached access tokens are decrypted and reused until shortly before expiry.
    A refresh response is persisted (including a rotated refresh token) so the
    next call avoids another round-trip. An ``invalid_grant`` refresh marks the
    account ``revoked`` and clears both credentials; transient failures leave
    the account connected so the user can retry.
    """
    if account.encrypted_access_token and account.access_token_expires_at:
        expires_at = as_utc(account.access_token_expires_at)
        refresh_at = datetime.now(timezone.utc) + timedelta(
            seconds=settings.gmail_access_token_skew_seconds
        )
        if expires_at is not None and expires_at > refresh_at:
            cached = decrypt_token(account.encrypted_access_token)
            if cached:
                return cached

    refresh_token = decrypt_token(account.encrypted_refresh_token)
    if refresh_token is None:
        raise ValueError("Stored refresh token could not be decrypted; reconnect the account.")

    try:
        tokens = google_oauth.refresh_access_token(refresh_token)
    except google_oauth.OAuthError as exc:
        if exc.invalid_grant:
            _mark_credentials_revoked(db, account)
            raise ValueError(
                "Gmail authorization expired or was revoked; reconnect the account."
            ) from exc
        raise

    _apply_token_response(account, tokens)
    db.flush()
    access = decrypt_token(account.encrypted_access_token)
    if access is None:
        raise ValueError("Refreshed access token could not be stored; reconnect the account.")
    return access


def _get_or_create_demo_account(db: Session, user: User) -> EmailAccount:
    account = db.execute(
        select(EmailAccount).where(
            EmailAccount.user_id == user.id,
            EmailAccount.provider == "gmail",
            EmailAccount.provider_account_id == DEMO_ACCOUNT_ADDRESS,
        )
    ).scalar_one_or_none()
    if account is None:
        account = EmailAccount(
            user_id=user.id,
            provider="gmail",
            provider_account_id=DEMO_ACCOUNT_ADDRESS,
            status="connected",
            granted_scopes=list(GMAIL_SCOPES),
            last_synced_at=datetime.now(timezone.utc),
        )
        db.add(account)
        db.flush()
    return account


def disconnect_account(db: Session, user: User, account: EmailAccount) -> EmailAccount:
    account.status = "disconnected"
    # The short-lived access token is useless once disconnected; never keep it.
    account.encrypted_access_token = None
    account.access_token_expires_at = None
    revoked = False
    if not settings.demo_mode and account.encrypted_refresh_token:
        token = decrypt_token(account.encrypted_refresh_token)
        if token:
            try:
                google_oauth.revoke_token(token)
                revoked = True
                # The credential is dead at the provider; do not keep it stored.
                account.encrypted_refresh_token = None
            except google_oauth.OAuthError:
                revoked = False  # best effort — never block the user-facing disconnect
    auth_service.record_audit(
        db,
        user.id,
        "account.disconnect",
        target=account.id,
        meta={"provider_revoked": revoked},
    )
    db.commit()
    db.refresh(account)
    return account


def _seed_emails(db: Session, account: EmailAccount) -> int:
    existing = db.execute(
        select(EmailMessage.provider_message_id).where(EmailMessage.account_id == account.id)
    ).scalars().all()
    known = set(existing)
    added = 0
    for seed in build_seed_messages():
        if seed["provider_message_id"] in known:
            continue
        message = EmailMessage(
            account_id=account.id,
            provider_message_id=seed["provider_message_id"],
            thread_id=seed["thread_id"],
            from_name=seed["from_name"],
            from_address=seed["from_address"],
            to_json=seed["to"],
            subject=seed["subject"],
            snippet=seed["snippet"],
            received_at=seed["received_at"],
            is_unread=seed["is_unread"],
            has_attachments=seed["has_attachments"],
        )
        db.add(message)
        db.flush()
        db.add(
            Classification(
                email_id=message.id,
                category=seed["category"],
                priority=seed["priority"],
                confidence=seed["confidence"],
                explanation=seed["explanation"],
                suggested_action=seed["suggested_action"],
                detected_deadline=seed["detected_deadline"],
                needs_review=seed["needs_review"],
                classifier_version=seed["classifier_version"],
            )
        )
        added += 1
    db.flush()
    return added


def sync_account(db: Session, user: User, account: EmailAccount) -> dict:
    if account.status != "connected":
        raise ValueError("Connect this account before syncing.")

    added = 0
    complete = True
    rotated = False
    if settings.demo_mode:
        added = _seed_emails(db, account)
    else:
        try:
            previous_refresh = account.encrypted_refresh_token
            access_token = get_valid_access_token(db, account)
            rotated = account.encrypted_refresh_token != previous_refresh
            client = GmailClient(access_token)
            try:
                result = new_gmail_messages(db, account, client, access_token)
                added = result["added"]
                complete = result["complete"]
            finally:
                client.close()
        except google_oauth.OAuthError as exc:
            raise ValueError(f"Gmail sync failed: {exc}") from exc
        except GmailAccessError as exc:
            if getattr(exc, "status_code", None) == 401:
                _mark_credentials_revoked(db, account)
                raise ValueError(
                    "Gmail rejected the stored authorization; reconnect the account."
                ) from exc
            raise ValueError(f"Gmail sync failed: {exc}") from exc

    account.last_synced_at = datetime.now(timezone.utc)
    total = db.execute(
        select(EmailMessage.id).where(EmailMessage.account_id == account.id)
    ).scalars().all()
    if not complete:
        status = "partial"
        message = (
            f"Partial sync: imported {added} new of at least {len(total)} messages "
            "(Gmail sync cap reached; check back after the next sync)."
        )
    elif added:
        status = "success"
        message = f"Checked {len(total)} messages, {added} new."
    else:
        status = "success"
        message = f"Checked {len(total)} messages, no new mail."
    db.add(
        SyncEvent(
            account_id=account.id,
            status=status,
            message="Sync completed" if complete else "Sync hit the configured cap",
            added=added,
        )
    )
    auth_service.record_audit(
        db,
        user.id,
        "account.sync",
        target=account.id,
        meta={"added": added, "complete": complete, "rotated": rotated},
    )
    db.commit()
    return {"added": added, "status": status, "message": message}


def get_sync_events(db: Session, user_id: str, limit: int = 20) -> list[SyncEvent]:
    stmt = (
        select(SyncEvent)
        .join(EmailAccount, SyncEvent.account_id == EmailAccount.id)
        .where(EmailAccount.user_id == user_id)
        .order_by(SyncEvent.created_at.desc())
        .limit(limit)
    )
    return list(db.execute(stmt).scalars().all())
