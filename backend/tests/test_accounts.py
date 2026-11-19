from __future__ import annotations

from app.services.demo_data import SEEDS
from tests.conftest import auth_headers, register


def _connected(client) -> dict[str, str]:
    data = register(client, email="owner@example.com")
    headers = auth_headers(data["accessToken"])
    client.post("/api/v1/accounts/gmail/connect", headers=headers)
    return headers


def test_connect_gmail_provisions_demo_mailbox(client):
    data = register(client)
    headers = auth_headers(data["accessToken"])
    response = client.post("/api/v1/accounts/gmail/connect", headers=headers)
    assert response.status_code == 200
    account = response.json()
    assert account["provider"] == "gmail"
    assert account["status"] == "connected"
    assert "https://www.googleapis.com/auth/gmail.readonly" in account["grantedScopes"]
    assert account["lastSyncedAt"] is not None

    emails = client.get("/api/v1/emails", headers=headers).json()
    assert emails["total"] == len(SEEDS)


def test_connect_is_idempotent(client):
    data = register(client)
    headers = auth_headers(data["accessToken"])
    client.post("/api/v1/accounts/gmail/connect", headers=headers)
    client.post("/api/v1/accounts/gmail/connect", headers=headers)
    accounts = client.get("/api/v1/accounts", headers=headers).json()
    assert len(accounts) == 1
    emails = client.get("/api/v1/emails", headers=headers).json()
    assert emails["total"] == len(SEEDS)


def test_sync_reports_success(client):
    headers = _connected(client)
    account_id = client.get("/api/v1/accounts", headers=headers).json()[0]["id"]
    response = client.post(f"/api/v1/accounts/{account_id}/sync", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "success"
    assert body["added"] == 0  # nothing new after the initial seed
    events = client.get("/api/v1/accounts/sync-events", headers=headers).json()
    assert len(events) == 1


def test_disconnect_hides_emails(client):
    headers = _connected(client)
    account_id = client.get("/api/v1/accounts", headers=headers).json()[0]["id"]

    response = client.delete(f"/api/v1/accounts/{account_id}", headers=headers)
    assert response.status_code == 200
    assert response.json()["status"] == "disconnected"
    assert client.get("/api/v1/emails", headers=headers).json()["total"] == 0


def test_sync_disconnected_account_conflicts(client):
    headers = _connected(client)
    account_id = client.get("/api/v1/accounts", headers=headers).json()[0]["id"]
    client.delete(f"/api/v1/accounts/{account_id}", headers=headers)
    response = client.post(f"/api/v1/accounts/{account_id}/sync", headers=headers)
    assert response.status_code == 409


def test_account_endpoints_require_auth(client):
    assert client.get("/api/v1/accounts").status_code == 401
    assert client.post("/api/v1/accounts/gmail/connect").status_code == 401
