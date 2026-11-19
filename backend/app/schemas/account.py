"""Mailbox account schemas."""

from __future__ import annotations

from datetime import datetime

from app.schemas.common import CamelModel


class AccountOut(CamelModel):
    id: str
    provider: str
    address: str
    status: str
    granted_scopes: list[str]
    last_synced_at: datetime | None
    created_at: datetime


class AccountStatusOut(CamelModel):
    account_id: str
    provider: str
    status: str
    connected: bool
    last_synced_at: str | None


class SyncResultOut(CamelModel):
    added: int
    status: str
    message: str


class SyncEventOut(CamelModel):
    account_id: str
    at: datetime
    status: str
    message: str
    added: int


class OAuthStartOut(CamelModel):
    authorization_url: str


class OAuthCompleteIn(CamelModel):
    code: str
    state: str
