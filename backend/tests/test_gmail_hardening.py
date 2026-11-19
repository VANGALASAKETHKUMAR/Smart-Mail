"""Phase 2 hardening: single-use OAuth state, token lifecycle, Gmail errors."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.core import config
from app.models import EmailAccount, OAuthState
from app.services import account_service, google_oauth, oauth_state_service
from app.services.gmail_client import GmailAccessError, GmailClient, GmailRateLimitError
from app.services.token_encryption import decrypt_token, encrypt_token
from tests.conftest import auth_headers, register


@pytest.fixture
def db_session(_clean_db):
    from app.db.session import SessionLocal

    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def user_row(db_session):
    from app.services.auth_service import register_user

    return register_user(db_session, "Hard", "hard@example.com", "Password123!")


@pytest.fixture
def gmail_account(db_session, user_row):
    account = EmailAccount(
        user_id=user_row.id,
        provider="gmail",
        provider_account_id="hard@gmail.com",
        status="connected",
        encrypted_refresh_token=encrypt_token("rt-123"),
    )
    db_session.add(account)
    db_session.commit()
    db_session.refresh(account)
    return account


# --------------------------------------------------------------------------
# Single-use OAuth state
# --------------------------------------------------------------------------

def test_oauth_state_is_single_use(db_session, user_row):
    state = oauth_state_service.issue(db_session, user_row.id)
    oauth_state_service.consume(db_session, state, user_row.id)
    with pytest.raises(ValueError, match="already been used"):
        oauth_state_service.consume(db_session, state, user_row.id)


def test_oauth_state_expired_row_is_rejected(db_session, user_row):
    state = oauth_state_service.issue(db_session, user_row.id)
    row = db_session.query(OAuthState).one()
    row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()

    with pytest.raises(ValueError, match="Invalid or expired"):
        oauth_state_service.consume(db_session, state, user_row.id)


def test_oauth_state_for_another_user_is_rejected(db_session, user_row):
    from app.services.auth_service import register_user

    other = register_user(db_session, "Other", "other@example.com", "Password123!")
    state = oauth_state_service.issue(db_session, user_row.id)

    with pytest.raises(ValueError, match="Invalid or expired"):
        oauth_state_service.consume(db_session, state, other.id)


def test_oauth_state_tampered_is_rejected(db_session, user_row):
    state = oauth_state_service.issue(db_session, user_row.id)
    with pytest.raises(ValueError, match="Invalid or expired"):
        oauth_state_service.consume(db_session, state + "x", user_row.id)


def test_oauth_callback_state_cannot_be_replayed(client, monkeypatch):
    monkeypatch.setattr(config.settings, "google_client_id", "client-abc")
    monkeypatch.setattr(config.settings, "google_client_secret", "secret")
    monkeypatch.setattr(config.settings, "demo_mode", False)

    data = register(client, email="replay@example.com")
    headers = auth_headers(data["accessToken"])
    auth_resp = client.post("/api/v1/accounts/gmail/auth-url", headers=headers)
    state = auth_resp.json()["authorizationUrl"].split("state=")[1].split("&")[0]

    monkeypatch.setattr(
        google_oauth,
        "exchange_code",
        lambda code, client=None: {"access_token": "at-1", "refresh_token": "rt-1"},
    )
    monkeypatch.setattr(
        google_oauth, "fetch_user_email", lambda token, client=None: "replay@example.com"
    )

    first = client.post(
        "/api/v1/accounts/gmail/callback",
        headers=headers,
        json={"code": "code-1", "state": state},
    )
    assert first.status_code == 200

    second = client.post(
        "/api/v1/accounts/gmail/callback",
        headers=headers,
        json={"code": "code-1", "state": state},
    )
    assert second.status_code == 400
    assert "already been used" in second.json()["detail"]


# --------------------------------------------------------------------------
# Access-token lifecycle
# --------------------------------------------------------------------------

def test_access_token_is_encrypted_and_cached(db_session, gmail_account, monkeypatch):
    monkeypatch.setattr(config.settings, "demo_mode", False)
    calls: list[str] = []

    def fake_refresh(refresh_token, client=None):
        calls.append(refresh_token)
        return {"access_token": "at-new", "refresh_token": "rt-rot", "expires_in": 3600}

    monkeypatch.setattr(google_oauth, "refresh_access_token", fake_refresh)

    assert account_service.get_valid_access_token(db_session, gmail_account) == "at-new"
    assert calls == ["rt-123"]
    db_session.refresh(gmail_account)
    assert gmail_account.encrypted_access_token
    assert "at-new" not in gmail_account.encrypted_access_token
    assert decrypt_token(gmail_account.encrypted_access_token) == "at-new"
    assert decrypt_token(gmail_account.encrypted_refresh_token) == "rt-rot"
    assert gmail_account.access_token_expires_at is not None

    # A second call reuses the cached token instead of refreshing again.
    assert account_service.get_valid_access_token(db_session, gmail_account) == "at-new"
    assert calls == ["rt-123"]


def test_expired_access_token_triggers_refresh(db_session, gmail_account, monkeypatch):
    monkeypatch.setattr(config.settings, "demo_mode", False)
    gmail_account.encrypted_access_token = encrypt_token("at-stale")
    gmail_account.access_token_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()

    calls: list[str] = []
    monkeypatch.setattr(
        google_oauth,
        "refresh_access_token",
        lambda rt, client=None: calls.append(rt) or {"access_token": "at-fresh"},
    )

    assert account_service.get_valid_access_token(db_session, gmail_account) == "at-fresh"
    assert calls == ["rt-123"]


def test_invalid_grant_marks_account_revoked(db_session, gmail_account, monkeypatch):
    monkeypatch.setattr(config.settings, "demo_mode", False)

    def reject(rt, client=None):
        raise google_oauth.OAuthError(
            "Token refresh failed: HTTP 400",
            status_code=400,
            error_code="invalid_grant",
        )

    monkeypatch.setattr(google_oauth, "refresh_access_token", reject)

    with pytest.raises(ValueError, match="revoked"):
        account_service.get_valid_access_token(db_session, gmail_account)

    db_session.refresh(gmail_account)
    assert gmail_account.status == "revoked"
    assert gmail_account.encrypted_refresh_token is None
    assert gmail_account.encrypted_access_token is None


def test_network_refresh_failure_keeps_account_connected(db_session, gmail_account, monkeypatch):
    monkeypatch.setattr(config.settings, "demo_mode", False)

    def unreachable(rt, client=None):
        raise google_oauth.OAuthError("Token refresh failed: network", retryable=True)

    monkeypatch.setattr(google_oauth, "refresh_access_token", unreachable)

    with pytest.raises(google_oauth.OAuthError):
        account_service.get_valid_access_token(db_session, gmail_account)

    db_session.refresh(gmail_account)
    assert gmail_account.status == "connected"
    assert decrypt_token(gmail_account.encrypted_refresh_token) == "rt-123"


def test_sync_without_credentials_asks_for_reconnect(db_session, gmail_account, monkeypatch):
    monkeypatch.setattr(config.settings, "demo_mode", False)
    gmail_account.encrypted_refresh_token = None
    db_session.commit()

    with pytest.raises(ValueError, match="decrypt"):
        account_service.sync_account(db_session, gmail_account.user, gmail_account)


def test_sync_401_marks_account_revoked(db_session, gmail_account, monkeypatch):
    monkeypatch.setattr(config.settings, "demo_mode", False)
    gmail_account.encrypted_access_token = encrypt_token("at-1")
    gmail_account.access_token_expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
    db_session.commit()

    def rejected(*args, **kwargs):
        raise GmailAccessError("Access token rejected (HTTP 401)", status_code=401)

    monkeypatch.setattr(account_service, "new_gmail_messages", rejected)

    with pytest.raises(ValueError, match="reconnect"):
        account_service.sync_account(db_session, gmail_account.user, gmail_account)

    db_session.refresh(gmail_account)
    assert gmail_account.status == "revoked"


# --------------------------------------------------------------------------
# Gmail client error handling
# --------------------------------------------------------------------------

def _client(handler) -> GmailClient:
    return GmailClient("at-123", client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_gmail_network_error_is_wrapped():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    client = _client(handler)
    with pytest.raises(GmailAccessError, match="network"):
        client.list_message_ids("at-123")
    client.close()


def test_gmail_403_quota_is_rate_limited():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403,
            json={
                "error": {
                    "errors": [{"reason": "rateLimitExceeded"}],
                    "status": "RESOURCE_EXHAUSTED",
                }
            },
        )

    client = _client(handler)
    with pytest.raises(GmailRateLimitError):
        client.list_message_ids("at-123")
    client.close()


def test_gmail_malformed_json_is_rejected():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not-json")

    client = _client(handler)
    with pytest.raises(GmailAccessError, match="malformed"):
        client.list_message_ids("at-123")
    client.close()


def test_gmail_skips_malformed_message_entries():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"messages": [{"id": "m1"}, {"no": "id"}, "junk", {"id": ""}]},
        )

    client = _client(handler)
    ids, complete = client.list_message_ids("at-123")
    client.close()
    assert ids == ["m1"]
    assert complete is True


def test_gmail_tolerates_malformed_metadata():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "payload": {
                    "headers": [
                        {"name": "Subject", "value": "Hello"},
                        "junk",
                        {"name": 1, "value": 2},
                    ]
                },
                "labelIds": "UNREAD",
            },
        )

    client = _client(handler)
    meta = client.get_message_metadata("msg-1", "at-123")
    client.close()
    assert meta["subject"] == "Hello"
    assert meta["is_unread"] is False
    assert meta["from_address"] == ""


def test_gmail_requires_an_access_token():
    with pytest.raises(GmailAccessError, match="Missing"):
        GmailClient("")


# --------------------------------------------------------------------------
# Account detail / status endpoints
# --------------------------------------------------------------------------

def test_account_detail_and_status_endpoints(client):
    data = register(client, email="detail@example.com")
    headers = auth_headers(data["accessToken"])
    account = client.post("/api/v1/accounts/gmail/connect", headers=headers).json()

    detail = client.get(f"/api/v1/accounts/{account['id']}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["address"] == account["address"]

    status = client.get(f"/api/v1/accounts/{account['id']}/status", headers=headers)
    assert status.status_code == 200
    body = status.json()
    assert body["accountId"] == account["id"]
    assert body["status"] == "connected"
    assert body["connected"] is True
    assert isinstance(body["lastSyncedAt"], str)


def test_account_detail_is_scoped_to_the_owner(client):
    owner = register(client, email="owner-detail@example.com")
    owner_headers = auth_headers(owner["accessToken"])
    account = client.post("/api/v1/accounts/gmail/connect", headers=owner_headers).json()

    intruder = register(client, email="intruder@example.com")
    intruder_headers = auth_headers(intruder["accessToken"])
    assert client.get(f"/api/v1/accounts/{account['id']}", headers=intruder_headers).status_code == 404
    assert (
        client.get(
            f"/api/v1/accounts/{account['id']}/status", headers=intruder_headers
        ).status_code
        == 404
    )
