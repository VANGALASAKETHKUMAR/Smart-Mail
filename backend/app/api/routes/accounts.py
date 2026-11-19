"""Mailbox account routes (Gmail connect / disconnect / sync)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, rate_limited
from app.db.session import get_db
from app.models import User
from app.schemas.account import (
    AccountOut,
    AccountStatusOut,
    OAuthCompleteIn,
    OAuthStartOut,
    SyncEventOut,
    SyncResultOut,
)
from app.services import account_service, google_oauth, serializers

router = APIRouter(prefix="/accounts", tags=["accounts"])


@router.get("", response_model=list[AccountOut])
def list_accounts(current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list:
    return [serializers.account_out(a) for a in account_service.list_accounts(db, current.id)]


@router.get("/sync-events", response_model=list[SyncEventOut])
def sync_events(current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list:
    events = account_service.get_sync_events(db, current.id)
    return [serializers.sync_event_out(e) for e in events]


@router.post("/gmail/connect", response_model=AccountOut)
def connect_gmail(current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    try:
        account = account_service.connect_gmail(db, current)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return serializers.account_out(account)


@router.post("/gmail/auth-url", response_model=OAuthStartOut)
def gmail_auth_url(
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Kick off Google OAuth (real Gmail; returns the Google consent URL)."""
    try:
        url = account_service.get_gmail_auth_url(db, current)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return {"authorization_url": url}


@router.post("/gmail/callback", response_model=AccountOut)
def gmail_oauth_callback(
    payload: OAuthCompleteIn,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Exchange the OAuth code for a connected Gmail account."""
    try:
        account = account_service.complete_gmail_oauth(db, current, payload.code, payload.state)
    except (ValueError, google_oauth.OAuthError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return serializers.account_out(account)


@router.get("/{account_id}", response_model=AccountOut)
def get_account(
    account_id: str,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Retrieve one connected account (scoped to the current user)."""
    account = account_service.get_account(db, current.id, account_id)
    if account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return serializers.account_out(account)


@router.get("/{account_id}/status", response_model=AccountStatusOut)
def get_account_status(
    account_id: str,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Check whether an account is still connected (and when it last synced)."""
    account = account_service.get_account(db, current.id, account_id)
    if account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return {
        "account_id": account.id,
        "provider": account.provider,
        "status": account.status,
        "connected": account.status == "connected",
        "last_synced_at": serializers.iso(account.last_synced_at),
    }


@router.delete("/{account_id}", response_model=AccountOut)
def disconnect_account(
    account_id: str,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    account = account_service.get_account(db, current.id, account_id)
    if account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    account = account_service.disconnect_account(db, current, account)
    return serializers.account_out(account)


@router.post("/{account_id}/sync", response_model=SyncResultOut)
def sync_account(
    account_id: str,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(rate_limited("gmail-sync", 6, 60, authenticated=True)),
) -> dict:
    account = account_service.get_account(db, current.id, account_id)
    if account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    try:
        return account_service.sync_account(db, current, account)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
