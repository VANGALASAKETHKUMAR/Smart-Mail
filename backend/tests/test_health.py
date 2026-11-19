from __future__ import annotations


def test_health(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "SmartMail AI"


def test_root(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "docs" in response.json()
