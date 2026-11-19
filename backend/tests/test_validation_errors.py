"""Regression tests: validation errors must never echo raw submitted values.

Pydantic v2 includes the offending ``input`` (and sometimes ``ctx``) in its
default error payloads. The global ``RequestValidationError`` handler in
``app/main.py`` strips both so secrets like passwords or OAuth codes are never
reflected back to the client, into logs, or into test output.
"""

from __future__ import annotations

import json

from tests.conftest import auth_headers, register


def _assert_sanitized(response, *sensitive: str) -> None:
    assert response.status_code == 422
    body = response.json()
    assert isinstance(body.get("detail"), list) and body["detail"], body
    for item in body["detail"]:
        # Static feedback only — never input values or internal context.
        assert set(item.keys()) <= {"type", "loc", "msg"}, item
    raw = response.text
    for value in sensitive:
        assert value not in raw, f"sensitive value leaked in 422: {value}"
    assert '"input"' not in raw


def test_login_password_too_long_does_not_echo_password(client):
    password = "X" * 300
    response = client.post("/api/v1/auth/login", json={"email": "a@b.com", "password": password})
    _assert_sanitized(response, password)


def test_login_invalid_email_does_not_echo_value(client):
    response = client.post(
        "/api/v1/auth/login", json={"email": "not-an-email", "password": "password123"}
    )
    _assert_sanitized(response, "not-an-email")


def test_register_wrong_type_does_not_echo_values(client):
    password_attempt = "correct-horse-staple"
    response = client.post(
        "/api/v1/auth/register",
        json={"displayName": 12345, "email": "me@example.com", "password": password_attempt},
    )
    _assert_sanitized(response, "12345", password_attempt)


def test_oauth_callback_invalid_payload_does_not_echo_code(client):
    data = register(client, email="oauth-leak@example.com")
    headers = auth_headers(data["accessToken"])
    response = client.post(
        "/api/v1/accounts/gmail/callback",
        headers=headers,
        json={"code": {"never": "sent"}, "state": "state-1"},
    )
    _assert_sanitized(response, '{"never": "sent"}', "never", "sent")


def test_malformed_json_body_never_echoes_the_raw_body(client):
    attacker_payload = '{"password": "supersecret-xyz",'
    response = client.post(
        "/api/v1/auth/login",
        content=attacker_payload,
        headers={"Content-Type": "application/json"},
    )
    _assert_sanitized(response, attacker_payload, "supersecret-xyz")


def test_still_returns_usable_field_level_feedback(client):
    response = client.post("/api/v1/auth/login", json={"email": "plain", "password": "password123"})
    body = response.json()
    assert body["error"] == "validation_error"
    first = body["detail"][0]
    assert first["loc"] == ["body", "email"]
    assert "msg" in first  # safe, static message for the UI to display