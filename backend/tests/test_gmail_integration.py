"""Phase 5: Google OAuth + Gmail read-only sync."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import httpx
import pytest

from app.core import config
from app.models import Classification, EmailAccount, EmailMessage, SyncEvent
from app.services import account_service, google_oauth
from app.services.token_encryption import decrypt_refresh_token, encrypt_refresh_token
from app.services.import_service import new_gmail_messages
from app.services.gmail_client import GmailClient, GmailAccessError
from tests.conftest import auth_headers, register


# --------------------------------------------------------------------------
# Token encryption
# --------------------------------------------------------------------------

def test_encrypt_round_trips_and_is_not_plaintext():
    encrypted = encrypt_refresh_token("secret-token-123")
    assert encrypted != "secret-token-123"
    assert decrypt_refresh_token(encrypted) == "secret-token-123"


def test_decrypt_garbage_returns_none():
    assert decrypt_refresh_token("not-valid-ciphertext") is None
    assert decrypt_refresh_token(None) is None


def test_encrypted_token_carries_a_key_fingerprint():
    encrypted = encrypt_refresh_token("rt-123")
    assert encrypted.startswith("k") and ":" in encrypted


def test_decrypt_survives_key_rotation(monkeypatch):
    # Write with the old active key...
    monkeypatch.setattr(config.settings, "token_encryption_key", "old-active-32-byte-key-0000000000000000")
    old_ciphertext = encrypt_refresh_token("rt-old")

    # ...then rotate: new key becomes active, the old one is kept for decryption.
    monkeypatch.setattr(config.settings, "token_encryption_key", "new-active-32-byte-key-0000000000000000")
    monkeypatch.setattr(config.settings, "token_encryption_keys", "old-active-32-byte-key-0000000000000000")

    # Rotation must never make stored tokens unreadable.
    assert decrypt_refresh_token(old_ciphertext) == "rt-old"
    fresh_ciphertext = encrypt_refresh_token("rt-new")
    assert decrypt_refresh_token(fresh_ciphertext) == "rt-new"


def test_decrypt_legacy_unprefixed_ciphertext_still_works(monkeypatch):
    # A token written before key versioning (no `kXXX:` header) decrypts too.
    from app.services import token_encryption

    monkeypatch.setattr(config.settings, "token_encryption_key", "legacy-key-00000000000000000000000000")
    legacy = token_encryption._fernet_from_raw(token_encryption._active_raw()).encrypt(b"rt-legacy").decode()
    assert not legacy.startswith("k")
    assert decrypt_refresh_token(legacy) == "rt-legacy"


def test_decrypt_with_unknown_key_returns_none(monkeypatch):
    monkeypatch.setattr(config.settings, "token_encryption_key", "key-a-000000000000000000000000000000000")
    ciphertext = encrypt_refresh_token("rt-secret")
    monkeypatch.setattr(config.settings, "token_encryption_key", "key-b-000000000000000000000000000000000")
    monkeypatch.setattr(config.settings, "token_encryption_keys", "")
    # Encrypted under a key no longer in the ring -> treated as unreadable so
    # the caller prompts for reconnection instead of a silent fallback.
    assert decrypt_refresh_token(ciphertext) is None


# --------------------------------------------------------------------------
# OAuth state + URL helpers
# --------------------------------------------------------------------------

def test_oauth_state_round_trip():
    state = google_oauth.sign_oauth_state("user-1")
    assert google_oauth.verify_oauth_state(state) == "user-1"


def test_oauth_state_tampered_is_rejected():
    state = google_oauth.sign_oauth_state("user-1")
    assert google_oauth.verify_oauth_state(state + "x") is None


def test_build_auth_url_requests_only_the_readonly_scope(monkeypatch):
    monkeypatch.setattr(config.settings, "google_client_id", "client-abc")
    url = google_oauth.build_auth_url("state-1")
    assert url.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    query = parse_qs(url.split("?", 1)[1])
    assert "client_id" in query and query["client_id"] == ["client-abc"]
    assert "access_type" in query and query["access_type"] == ["offline"]
    assert "state" in query and query["state"] == ["state-1"]
    scopes = query.get("scope", [""])[0].split()
    assert scopes == ["https://www.googleapis.com/auth/gmail.readonly"]
    for forbidden in ("send", "delete", "modify", "openid", "email"):
        assert forbidden not in scopes, f"scope contract regressed: {forbidden} requested"


# --------------------------------------------------------------------------
# Token exchange / refresh / userinfo against mocked Google
# --------------------------------------------------------------------------

from urllib.parse import parse_qs


def _token_transport(
    access_token: str = "at-123",
    refresh_token: str = "rt-123",
    email: str = "real.user@gmail.com",
) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/token"):
            form = parse_qs(request.content.decode())
            grant_type = form.get("grant_type", ["authorization_code"])[0]
            if grant_type == "refresh_token":
                return httpx.Response(200, json={"access_token": access_token})
            return httpx.Response(
                200,
                json={"access_token": access_token, "refresh_token": refresh_token},
            )
        if request.url.path.endswith("/users/me/profile"):
            return httpx.Response(200, json={"emailAddress": email})
        return httpx.Response(404, json={"error": "unexpected"})

    return httpx.MockTransport(handler)


def test_exchange_code_success():
    with httpx.Client(transport=_token_transport()) as client:
        tokens = google_oauth.exchange_code("code-1", client=client)
    assert tokens["access_token"] == "at-123"


def test_exchange_code_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": "invalid_grant"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(google_oauth.OAuthError):
            google_oauth.exchange_code("code-bad", client=client)


def test_refresh_access_token_success():
    with httpx.Client(transport=_token_transport()) as client:
        tokens = google_oauth.refresh_access_token("rt-123", client=client)
    assert tokens["access_token"] == "at-123"


def test_fetch_user_email():
    with httpx.Client(transport=_token_transport(email="jay@gmail.com")) as client:
        assert google_oauth.fetch_user_email("at-123", client=client) == "jay@gmail.com"


def test_fetch_user_email_missing_identity_raises():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(google_oauth.OAuthError, match="no usable email address"):
            google_oauth.fetch_user_email("at-123", client=client)


def test_fetch_user_email_provider_error_raises():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "server_error"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(google_oauth.OAuthError, match="500"):
            google_oauth.fetch_user_email("at-123", client=client)


# --------------------------------------------------------------------------
# Gmail metadata client
# --------------------------------------------------------------------------

def _message_payload(**overrides):
    payload = {
        "id": "msg-1",
        "threadId": "thread-1",
        "labelIds": ["UNREAD", "INBOX"],
        "snippet": "Please review the sprint plan.",
        "payload": {
            "mimeType": "multipart/alternative",
            "headers": [
                {"name": "From", "value": "Sameer <sameer@brightstack.io>"},
                {"name": "To", "value": "me@gmail.com, other@gmail.com"},
                {"name": "Subject", "value": "Sprint review"},
                {"name": "Date", "value": "Tue, 12 Oct 2026 09:00:00 +0000"},
            ],
            "filename": "",
            "parts": [
                {
                    "mimeType": "text/plain",
                    "filename": "",
                    "headers": [{"name": "Content-Type", "value": "text/plain"}],
                }
            ],
        },
    }
    payload.update(overrides)
    return payload


def _gmail_transport(messages: list[str]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/messages"):
            return httpx.Response(200, json={"messages": [{"id": m} for m in messages]})
        if "/messages/" in path:
            msg_id = path.rsplit("/", 1)[-1]
            if msg_id in messages:
                return httpx.Response(200, json=_message_payload(id=msg_id))
            return httpx.Response(404, json={"error": "not found"})
        return httpx.Response(404, json={"error": "unexpected"})

    return httpx.MockTransport(handler)


def test_gmail_list_and_metadata():
    with httpx.Client(transport=_gmail_transport(["msg-1"])) as transport_client:
        client = GmailClient("at-123", client=transport_client)
        ids, complete = client.list_message_ids("at-123")
        assert ids == ["msg-1"]
        assert complete is True
        meta = client.get_message_metadata("msg-1", "at-123")
        client.close()

    assert meta["provider_message_id"] == "msg-1"
    assert meta["thread_id"] == "thread-1"
    assert meta["from_name"] == "Sameer"
    assert meta["from_address"] == "sameer@brightstack.io"
    assert meta["subject"] == "Sprint review"
    assert meta["snippet"] == "Please review the sprint plan."
    assert meta["is_unread"] is True
    assert meta["has_attachments"] is False
    assert meta["received_at"].tzinfo is not None


def test_gmail_metadata_with_attachment():
    payload = _message_payload(
        payload={
            "mimeType": "multipart/mixed",
            "filename": "",
            "headers": [{"name": "Subject", "value": "With file"}],
            "parts": [
                {"mimeType": "application/pdf", "filename": "report.pdf", "headers": []}
            ],
        }
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    with httpx.Client(transport=httpx.MockTransport(handler)) as transport_client:
        client = GmailClient("at-123", client=transport_client)
        meta = client.get_message_metadata("msg-1", "at-123")
        client.close()
    assert meta["has_attachments"] is True


def test_gmail_metadata_401_raises():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "invalid_grant"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as transport_client:
        client = GmailClient("bad-token", client=transport_client)
        with pytest.raises(Exception, match="401"):
            client.list_message_ids("bad-token")
        client.close()


# --------------------------------------------------------------------------
# Pagination (nextPageToken following + the safety cap)
# --------------------------------------------------------------------------

def test_list_message_ids_follows_next_page_token():
    captured: list[str] = []
    pages = [
        {"messages": [{"id": "m1"}, {"id": "m2"}], "nextPageToken": "tok-2"},
        {"messages": [{"id": "m3"}], "nextPageToken": None},
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request.url.query.decode())
        token = parse_qs(request.url.query.decode()).get("pageToken", [None])[0]
        if token is None:
            return httpx.Response(200, json=pages[0])
        return httpx.Response(200, json=pages[1])

    with httpx.Client(transport=httpx.MockTransport(handler)) as transport_client:
        client = GmailClient("at-123", client=transport_client)
        ids, complete = client.list_message_ids("at-123", page_size=2, cap=10)
        client.close()

    assert ids == ["m1", "m2", "m3"]
    assert complete is True
    assert "maxResults=2" in captured[0]
    assert "pageToken=tok-2" in captured[1]


def test_list_message_ids_stops_at_the_cap():
    requests_seen: list[str] = []
    pages = {
        None: {"messages": [{"id": "m1"}, {"id": "m2"}], "nextPageToken": "tok-2"},
        "tok-2": {"messages": [{"id": "m3"}, {"id": "m4"}], "nextPageToken": "tok-3"},
        "tok-3": {"messages": [{"id": "m5"}], "nextPageToken": None},
    }

    def handler(request: httpx.Request) -> httpx.Response:
        requests_seen.append(request.url.query.decode())
        token = parse_qs(request.url.query.decode()).get("pageToken", [None])[0]
        return httpx.Response(200, json=pages[token])

    with httpx.Client(transport=httpx.MockTransport(handler)) as transport_client:
        client = GmailClient("at-123", client=transport_client)
        ids, complete = client.list_message_ids("at-123", page_size=2, cap=3)
        client.close()

    # Cap-3 was reached during page 2, so page 3 was never requested and the
    # result is honestly flagged as incomplete (a page can overshoot the cap by
    # up to page_size before the cap is noticed between pages).
    assert ids == ["m1", "m2", "m3", "m4"]
    assert complete is False
    assert len(requests_seen) == 2
    assert "pageToken=tok-2" in requests_seen[1]


def test_list_message_ids_empty_page():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"messages": [], "nextPageToken": None})

    with httpx.Client(transport=httpx.MockTransport(handler)) as transport_client:
        client = GmailClient("at-123", client=transport_client)
        ids, complete = client.list_message_ids("at-123")
        client.close()

    assert ids == []
    assert complete is True


def test_list_message_ids_429_raises():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": "rateLimitExceeded"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as transport_client:
        client = GmailClient("at-123", client=transport_client)
        with pytest.raises(GmailAccessError, match="429"):
            client.list_message_ids("at-123")
        client.close()


def test_list_message_ids_non_advancing_token_raises():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"messages": [{"id": "m1"}], "nextPageToken": "same-token"}
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as transport_client:
        client = GmailClient("at-123", client=transport_client)
        with pytest.raises(GmailAccessError, match="non-advancing"):
            client.list_message_ids("at-123", page_size=1, cap=10)
        client.close()


def test_import_reports_partial_when_cap_truncates(db_session, demo_account):
    def handler(request: httpx.Request) -> httpx.Response:
        token = parse_qs(request.url.query.decode()).get("pageToken", [None])[0]
        if token is None:
            return httpx.Response(
                200, json={"messages": [{"id": "p1m1"}, {"id": "p1m2"}], "nextPageToken": "tok-2"}
            )
        return httpx.Response(200, json={"messages": [{"id": "p2m1"}], "nextPageToken": None})

    client = GmailClient("at-123", client=httpx.Client(transport=httpx.MockTransport(handler)))
    result = new_gmail_messages(db_session, demo_account, client, "at-123", page_size=2, cap=2)
    client.close()

    assert result["added"] == 2
    assert result["complete"] is False
    rows = db_session.query(EmailMessage).filter_by(account_id=demo_account.id).all()
    assert len(rows) == 2


def test_import_is_idempotent_across_pages_with_repeated_ids(db_session, demo_account):
    def handler(request: httpx.Request) -> httpx.Response:
        token = parse_qs(request.url.query.decode()).get("pageToken", [None])[0]
        if token is None:
            return httpx.Response(
                200, json={"messages": [{"id": "m1"}, {"id": "m2"}], "nextPageToken": "tok-2"}
            )
        return httpx.Response(200, json={"messages": [{"id": "m1"}], "nextPageToken": None})

    client = GmailClient("at-123", client=httpx.Client(transport=httpx.MockTransport(handler)))
    result = new_gmail_messages(db_session, demo_account, client, "at-123", page_size=2, cap=10)
    client.close()

    assert result["added"] == 2
    assert result["complete"] is True
    rows = db_session.query(EmailMessage).filter_by(account_id=demo_account.id).all()
    assert len(rows) == 2  # "m1" appears on two pages but is stored once


def test_provider_error_mid_pagination_propagates(db_session, demo_account):
    def handler(request: httpx.Request) -> httpx.Response:
        token = parse_qs(request.url.query.decode()).get("pageToken", [None])[0]
        if token is None:
            return httpx.Response(
                200, json={"messages": [{"id": "m1"}], "nextPageToken": "tok-2"}
            )
        return httpx.Response(500, json={"error": "backendError"})

    client = GmailClient("at-123", client=httpx.Client(transport=httpx.MockTransport(handler)))
    with pytest.raises(GmailAccessError, match="500"):
        new_gmail_messages(db_session, demo_account, client, "at-123", page_size=1, cap=10)
    client.close()
    # Nothing was committed for the interrupted run.
    rows = db_session.query(EmailMessage).filter_by(account_id=demo_account.id).all()
    assert rows == []


# --------------------------------------------------------------------------
# Import service (metadata-only sync + classification)
# --------------------------------------------------------------------------

def test_new_gmail_messages_seed_and_classify(db_session, demo_account):
    client = GmailClient("at-123", client=httpx.Client(transport=_gmail_transport(["msg-1", "msg-2"])))
    result = new_gmail_messages(db_session, demo_account, client, "at-123")
    client.close()

    assert result["added"] == 2
    assert result["complete"] is True
    messages = db_session.query(EmailMessage).filter_by(account_id=demo_account.id).all()
    assert len(messages) == 2
    classifications = db_session.query(Classification).filter(
        Classification.email_id.in_([m.id for m in messages])
    ).all()
    assert len(classifications) == 2
    for classification in classifications:
        assert classification.category
        assert classification.classifier_version == "rules-1.0.0"


def test_new_gmail_messages_skips_existing(db_session, demo_account):
    client = GmailClient("at-123", client=httpx.Client(transport=_gmail_transport(["msg-1"])))
    first = new_gmail_messages(db_session, demo_account, client, "at-123")
    client.close()
    client = GmailClient("at-123", client=httpx.Client(transport=_gmail_transport(["msg-1"])))
    second = new_gmail_messages(db_session, demo_account, client, "at-123")
    client.close()

    assert first["added"] == 1
    assert second["added"] == 0


# --------------------------------------------------------------------------
# Account service wiring (service-level)
# --------------------------------------------------------------------------

@pytest.fixture
def demo_account(db_session, user_row):
    account = EmailAccount(
        user_id=user_row.id,
        provider="gmail",
        provider_account_id="real.user@gmail.com",
        status="connected",
        encrypted_refresh_token=encrypt_refresh_token("rt-123"),
    )
    db_session.add(account)
    db_session.flush()
    return account


@pytest.fixture
def user_row(db_session):
    from app.models import User
    from app.services.auth_service import register_user

    user = register_user(db_session, "Real", "real@example.com", "Password123!")
    return user


@pytest.fixture
def db_session(_clean_db):
    from app.db.session import SessionLocal

    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def test_account_service_oauth_round_trip(client, monkeypatch):
    monkeypatch.setattr(config.settings, "google_client_id", "client-abc")
    monkeypatch.setattr(config.settings, "google_client_secret", "secret")
    monkeypatch.setattr(config.settings, "demo_mode", False)

    data = register(client, email="oauth-owner@example.com")
    headers = auth_headers(data["accessToken"])

    auth_resp = client.post("/api/v1/accounts/gmail/auth-url", headers=headers)
    assert auth_resp.status_code == 200
    assert "accounts.google.com" in auth_resp.json()["authorizationUrl"]

    state = auth_resp.json()["authorizationUrl"].split("state=")[1].split("&")[0]
    monkeypatch.setattr(
        google_oauth,
        "exchange_code",
        lambda code, client=None: {"access_token": "at-123", "refresh_token": "rt-123"},
    )
    monkeypatch.setattr(
        google_oauth,
        "fetch_user_email",
        lambda access_token, client=None: "oauth-owner@example.com",
    )

    callback = client.post(
        "/api/v1/accounts/gmail/callback",
        headers=headers,
        json={"code": "code-1", "state": state},
    )
    assert callback.status_code == 200
    account = callback.json()
    assert account["status"] == "connected"
    assert account["address"] == "oauth-owner@example.com"

    stored = client.get("/api/v1/accounts", headers=headers).json()
    assert len(stored) == 1
    assert stored[0]["provider"] == "gmail"


def test_oauth_callback_provider_error_returns_clean_400(client, monkeypatch):
    """A Google-side rejection must surface as a clean 400, never a bare 500."""
    monkeypatch.setattr(config.settings, "google_client_id", "client-abc")
    monkeypatch.setattr(config.settings, "google_client_secret", "secret")
    monkeypatch.setattr(config.settings, "demo_mode", False)

    data = register(client, email="oauth-fail@example.com")
    headers = auth_headers(data["accessToken"])

    auth_resp = client.post("/api/v1/accounts/gmail/auth-url", headers=headers)
    state = auth_resp.json()["authorizationUrl"].split("state=")[1].split("&")[0]

    monkeypatch.setattr(
        google_oauth,
        "exchange_code",
        lambda code, client=None: (_ for _ in ()).throw(
            google_oauth.OAuthError("Token exchange failed: HTTP 400")
        ),
    )

    callback = client.post(
        "/api/v1/accounts/gmail/callback",
        headers=headers,
        json={"code": "code-bad", "state": state},
    )
    assert callback.status_code == 400
    body = callback.json()
    assert "Token exchange failed" in body["detail"]
    assert "code-bad" not in body["detail"]


def test_sync_partial_cap_is_reported_honestly(db_session, demo_account, user_row, monkeypatch):
    """A cap-truncated sync must never be reported as a complete success."""
    monkeypatch.setattr(config.settings, "demo_mode", False)
    monkeypatch.setattr(
        google_oauth, "refresh_access_token", lambda rt, client=None: {"access_token": "at-1"}
    )
    monkeypatch.setattr(
        account_service,
        "new_gmail_messages",
        lambda *a, **k: {"added": 2, "complete": False},
    )

    result = account_service.sync_account(db_session, user_row, demo_account)
    assert result["status"] == "partial"
    assert "cap" in result["message"]
    assert result["added"] == 2

    events = db_session.query(SyncEvent).filter_by(account_id=demo_account.id).all()
    assert len(events) == 1
    assert events[0].status == "partial"
    assert events[0].added == 2


def test_sync_persists_a_rotated_refresh_token(db_session, demo_account, user_row, monkeypatch):
    """If Google rotates the refresh token, the new one is stored safely."""
    monkeypatch.setattr(config.settings, "demo_mode", False)
    monkeypatch.setattr(
        google_oauth,
        "refresh_access_token",
        lambda rt, client=None: {"access_token": "at-2", "refresh_token": "rt-ROTATED"},
    )
    monkeypatch.setattr(
        account_service, "new_gmail_messages", lambda *a, **k: {"added": 1, "complete": True}
    )

    account_service.sync_account(db_session, user_row, demo_account)
    db_session.refresh(demo_account)
    assert decrypt_refresh_token(demo_account.encrypted_refresh_token) == "rt-ROTATED"


def test_sync_with_unreadable_token_asks_for_reconnect(db_session, demo_account, user_row, monkeypatch):
    monkeypatch.setattr(config.settings, "demo_mode", False)
    demo_account.encrypted_refresh_token = "kDEADBEEF:garbage-that-cannot-decrypt"
    with pytest.raises(ValueError, match="decrypt"):
        account_service.sync_account(db_session, user_row, demo_account)


def test_disconnect_revokes_provider_token_and_clears_storage(db_session, demo_account, user_row, monkeypatch):
    monkeypatch.setattr(config.settings, "demo_mode", False)
    revoked: list[str] = []
    monkeypatch.setattr(
        google_oauth, "revoke_token", lambda rt, client=None: revoked.append(rt) or None
    )

    account = account_service.disconnect_account(db_session, user_row, demo_account)
    assert account.status == "disconnected"
    assert revoked == ["rt-123"]
    # The credential is dead at the provider: do not keep it at rest.
    assert account.encrypted_refresh_token is None


def test_disconnect_survives_provider_revocation_failure(db_session, demo_account, user_row, monkeypatch):
    """Provider revocation is best-effort and must never block the disconnect."""
    monkeypatch.setattr(config.settings, "demo_mode", False)

    def fail_revoke(rt, client=None):
        raise google_oauth.OAuthError("revoke failed")

    monkeypatch.setattr(google_oauth, "revoke_token", fail_revoke)

    account = account_service.disconnect_account(db_session, user_row, demo_account)
    assert account.status == "disconnected"
    # Revocation failed, so the stored credential is kept intact.
    assert decrypt_refresh_token(account.encrypted_refresh_token) == "rt-123"