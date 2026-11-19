from __future__ import annotations

import json

from tests.conftest import auth_headers, register


def _connected_headers(client, email: str = "data@example.com") -> dict[str, str]:
    data = register(client, email=email)
    headers = auth_headers(data["accessToken"])
    client.post("/api/v1/accounts/gmail/connect", headers=headers)
    return headers


def test_export_contains_user_data(client):
    headers = _connected_headers(client)
    response = client.get("/api/v1/data/export", headers=headers)
    assert response.status_code == 200
    payload = json.loads(response.content)
    assert payload["user"]["email"] == "data@example.com"
    assert len(payload["emails"]) > 0
    assert len(payload["accounts"]) == 1


def test_delete_all_data_removes_mailbox_data(client):
    headers = _connected_headers(client)
    assert client.delete("/api/v1/data", headers=headers).status_code == 204

    assert client.get("/api/v1/accounts", headers=headers).json() == []
    assert client.get("/api/v1/emails", headers=headers).json()["total"] == 0

    prefs = client.get("/api/v1/preferences", headers=headers).json()
    assert prefs["aiConsent"] is False


def test_data_requires_auth(client):
    assert client.get("/api/v1/data/export").status_code == 401
    assert client.delete("/api/v1/data").status_code == 401
