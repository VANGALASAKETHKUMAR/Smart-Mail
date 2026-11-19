from __future__ import annotations

from tests.conftest import auth_headers, register


def test_default_preferences(client):
    data = register(client)
    headers = auth_headers(data["accessToken"])
    prefs = client.get("/api/v1/preferences", headers=headers).json()
    assert prefs["defaultView"] == "priority"
    assert prefs["aiConsent"] is False
    assert prefs["reviewThreshold"] == 0.55
    assert prefs["notifications"]["emailDigest"] is True


def test_update_preferences_and_consent(client):
    data = register(client)
    headers = auth_headers(data["accessToken"])
    response = client.patch(
        "/api/v1/preferences",
        headers=headers,
        json={"aiConsent": True, "defaultView": "all", "reviewThreshold": 0.7},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["aiConsent"] is True
    assert body["defaultView"] == "all"
    assert body["reviewThreshold"] == 0.7

    persisted = client.get("/api/v1/preferences", headers=headers).json()
    assert persisted["aiConsent"] is True


def test_update_notifications(client):
    data = register(client)
    headers = auth_headers(data["accessToken"])
    response = client.patch(
        "/api/v1/preferences",
        headers=headers,
        json={"notifications": {"emailDigest": False, "highPriorityPush": True, "reviewReminders": False}},
    )
    assert response.status_code == 200
    notifications = response.json()["notifications"]
    assert notifications["emailDigest"] is False
    assert notifications["reviewReminders"] is False


def test_preferences_require_auth(client):
    assert client.get("/api/v1/preferences").status_code == 401
