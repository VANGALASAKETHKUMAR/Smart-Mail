from __future__ import annotations

from tests.conftest import auth_headers, register


def test_first_user_sees_no_email_until_gmail_connected(client):
    data = register(client, email="iso-a@example.com")
    headers = auth_headers(data["accessToken"])
    response = client.get("/api/v1/emails", headers=headers)
    assert response.status_code == 200
    assert response.json()["total"] == 0


def test_email_data_is_isolated_between_users(client):
    user_a = register(client, email="a@example.com")
    user_b = register(client, email="b@example.com")
    headers_a = auth_headers(user_a["accessToken"])
    headers_b = auth_headers(user_b["accessToken"])

    connect = client.post("/api/v1/accounts/gmail/connect", headers=headers_a)
    assert connect.status_code == 200

    list_a = client.get("/api/v1/emails", headers=headers_a).json()
    list_b = client.get("/api/v1/emails", headers=headers_b).json()
    assert list_a["total"] > 0
    assert list_b["total"] == 0

    some_id = list_a["items"][0]["id"]
    assert client.get(f"/api/v1/emails/{some_id}", headers=headers_b).status_code == 404
    assert client.get(f"/api/v1/emails/{some_id}", headers=headers_a).status_code == 200


def test_account_list_is_scoped_to_user(client):
    user_a = register(client, email="acct-a@example.com")
    user_b = register(client, email="acct-b@example.com")
    ha = auth_headers(user_a["accessToken"])
    hb = auth_headers(user_b["accessToken"])

    client.post("/api/v1/accounts/gmail/connect", headers=ha)

    assert len(client.get("/api/v1/accounts", headers=ha).json()) == 1
    assert client.get("/api/v1/accounts", headers=hb).json() == []
