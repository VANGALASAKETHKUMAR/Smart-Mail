from __future__ import annotations

from tests.conftest import auth_headers, register


def test_register_returns_token_and_user(client):
    body = register(client, email="alice@example.com", name="Alice")
    assert body["accessToken"]
    assert body["tokenType"] == "bearer"
    assert body["user"]["displayName"] == "Alice"
    assert body["user"]["email"] == "alice@example.com"
    assert body["user"]["authProvider"] == "password"
    assert body["user"]["isDemo"] is False


def test_register_rejects_duplicate_email(client):
    register(client, email="dup@example.com")
    response = client.post(
        "/api/v1/auth/register",
        json={"displayName": "Dup", "email": "dup@example.com", "password": "Password123!"},
    )
    assert response.status_code == 409


def test_register_validates_password_length_and_complexity(client):
    too_short = client.post(
        "/api/v1/auth/register",
        json={"displayName": "X", "email": "short@example.com", "password": "short"},
    )
    assert too_short.status_code == 422
    # Long but a single character class: still rejected by the policy.
    weak = client.post(
        "/api/v1/auth/register",
        json={"displayName": "X", "email": "weak@example.com", "password": "abcdefghij"},
    )
    assert weak.status_code == 422
    detail = weak.json()["detail"]
    # The submitted password must not be echoed back in the 422 body.
    assert "abcdefghij" not in weak.text


def test_login_success_and_failure(client):
    register(client, email="login@example.com", password="Password123!")
    bad = client.post("/api/v1/auth/login", json={"email": "login@example.com", "password": "wrongpass"})
    assert bad.status_code == 401
    good = client.post("/api/v1/auth/login", json={"email": "login@example.com", "password": "Password123!"})
    assert good.status_code == 200
    assert good.json()["user"]["email"] == "login@example.com"


def test_logout_revokes_the_token_immediately(client):
    data = register(client)
    assert client.get("/api/v1/auth/me", headers=auth_headers(data["accessToken"])).status_code == 200
    assert client.post("/api/v1/auth/logout", headers=auth_headers(data["accessToken"])).status_code == 204
    # Same JWT, still unexpired, but its session is revoked -> 401.
    assert client.get("/api/v1/auth/me", headers=auth_headers(data["accessToken"])).status_code == 401


def test_password_reset_round_trip_revokes_other_sessions(client):
    register(client, email="reset@example.com", password="Password123!")
    first = client.post(
        "/api/v1/auth/login", json={"email": "reset@example.com", "password": "Password123!"}
    ).json()
    second = client.post(
        "/api/v1/auth/login", json={"email": "reset@example.com", "password": "Password123!"}
    ).json()
    assert client.get("/api/v1/auth/me", headers=auth_headers(first["accessToken"])).status_code == 200
    assert client.get("/api/v1/auth/me", headers=auth_headers(second["accessToken"])).status_code == 200

    reset = client.post("/api/v1/auth/password-reset", json={"email": "reset@example.com"})
    assert reset.status_code == 202
    dev_token = reset.json().get("devResetToken")
    assert dev_token, "test environment must expose the reset token for the local flow"

    confirm = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": dev_token, "password": "NewPassword1!"},
    )
    assert confirm.status_code == 200
    fresh = confirm.json()["accessToken"]
    assert fresh

    # Old sessions are all revoked by the reset; the fresh token works and the
    # new password logs in.
    for token in (first["accessToken"], second["accessToken"]):
        assert client.get("/api/v1/auth/me", headers=auth_headers(token)).status_code == 401
    assert client.get("/api/v1/auth/me", headers=auth_headers(fresh)).status_code == 200
    login = client.post(
        "/api/v1/auth/login", json={"email": "reset@example.com", "password": "NewPassword1!"}
    )
    assert login.status_code == 200


def test_password_reset_confirm_rejects_bad_token(client):
    register(client, email="rut@example.com")
    bad = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": "no-such-token-at-all", "password": "NewPassword1!"},
    )
    assert bad.status_code == 400


def test_sessions_can_be_listed_and_revoked(client):
    first = client.post("/api/v1/auth/register", json={
        "displayName": "Multi",
        "email": "multi@example.com",
        "password": "Password123!",
    }).json()
    second = client.post(
        "/api/v1/auth/login", json={"email": "multi@example.com", "password": "Password123!"}
    ).json()
    sessions = client.get("/api/v1/auth/sessions", headers=auth_headers(second["accessToken"])).json()
    assert len(sessions) == 2
    current = next(s for s in sessions if s["current"])
    other = next(s for s in sessions if not s["current"])
    assert other["id"]

    revoke = client.delete(
        f"/api/v1/auth/sessions/{other['id']}", headers=auth_headers(second["accessToken"])
    )
    assert revoke.status_code == 204
    assert client.get("/api/v1/auth/me", headers=auth_headers(first["accessToken"])).status_code == 401
    assert client.get("/api/v1/auth/me", headers=auth_headers(second["accessToken"])).status_code == 200


def test_rate_limit_returned_429_with_retry_after(client):
    payload = {"email": "limit@example.com", "password": "Password123!"}
    response = None
    for _ in range(21):
        response = client.post("/api/v1/auth/login", json=payload)
    assert response.status_code == 429
    assert response.headers.get("retry-after")
    body = response.json()
    assert body["error"] == "http_error"
    assert "too many requests" in body["detail"].lower()


def test_rate_limit_skipped_when_disabled(client, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    payload = {"email": "limit@example.com", "password": "Password123!"}
    codes = {client.post("/api/v1/auth/login", json=payload).status_code for _ in range(21)}
    assert codes == {401}


def test_me_requires_authentication(client):
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer nonsense"}).status_code == 401


def test_me_returns_current_user(client):
    data = register(client)
    response = client.get("/api/v1/auth/me", headers=auth_headers(data["accessToken"]))
    assert response.status_code == 200
    assert response.json()["email"] == "student@example.com"


def test_demo_login(client):
    response = client.post("/api/v1/auth/demo")
    assert response.status_code == 200
    assert response.json()["user"]["isDemo"] is True


def test_password_reset_is_accepted_without_enumeration(client):
    response = client.post("/api/v1/auth/password-reset", json={"email": "nobody@example.com"})
    assert response.status_code == 202


def test_legacy_auth_google_routes_removed(client):
    # Gmail OAuth now lives under /accounts/gmail/* (Phase 5). The old
    # /auth/google endpoints were dead ends and have been removed.
    assert client.get("/api/v1/auth/google/start").status_code == 404
