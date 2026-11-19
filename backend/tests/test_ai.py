"""Phase 6: AI adapter — strict schema, consent gating, rules-authoritative fallback."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core import config
from app.services.ai import (
    AIAnalysisInput,
    AIAnalysisResult,
    AIUnavailableError,
    MockAIProvider,
    get_provider,
)
from app.services.ai import service as ai_service
from tests.conftest import auth_headers, register


def _connected_headers(client, email: str = "ai@example.com") -> dict[str, str]:
    data = register(client, email=email)
    headers = auth_headers(data["accessToken"])
    client.post("/api/v1/accounts/gmail/connect", headers=headers)
    return headers


def _first_email_id(client, headers) -> str:
    return client.get("/api/v1/emails", headers=headers, params={"pageSize": 1}).json()["items"][0]["id"]


def _enable_ai(monkeypatch):
    monkeypatch.setattr(config.settings, "ai_enabled", True)
    monkeypatch.setattr(config.settings, "ai_provider", "mock")


# --------------------------------------------------------------------------
# Strict output schema
# --------------------------------------------------------------------------

def test_strict_schema_rejects_extra_fields():
    with pytest.raises(ValidationError):
        AIAnalysisResult(
            category="Work",
            priority="YELLOW",
            confidence=0.8,
            explanation="ok",
            suggested_action="Reply",
            extra="smuggled instructions",  # type: ignore[call-arg]
        )


def test_strict_schema_rejects_unknown_category():
    with pytest.raises(ValidationError):
        AIAnalysisResult(
            category="FakeCategory",
            priority="YELLOW",
            confidence=0.8,
            explanation="ok",
            suggested_action="Reply",
        )


def test_strict_schema_rejects_out_of_range_confidence():
    with pytest.raises(ValidationError):
        AIAnalysisResult(
            category="Work",
            priority="YELLOW",
            confidence=2.5,
            explanation="ok",
            suggested_action="Reply",
        )


def test_mock_provider_is_deterministic_and_valid():
    provider = MockAIProvider()
    result = provider.analyze(
        AIAnalysisInput(
            subject="Quarterly report is ready",
            snippet="Q3 numbers are attached",
            received_at="2026-09-10T09:00:00Z",
        )
    )
    assert isinstance(result, AIAnalysisResult)
    assert result.provider == "mock"
    second = provider.analyze(AIAnalysisInput(subject="Quarterly report is ready"))
    assert second.explanation == result.explanation


def test_unprovisioned_provider_raises():
    with pytest.raises(AIUnavailableError):
        get_provider("anthropic")


def test_get_provider_defaults_to_mock():
    assert isinstance(get_provider(None), MockAIProvider)
    assert isinstance(get_provider("mock"), MockAIProvider)


# --------------------------------------------------------------------------
# Status endpoint
# --------------------------------------------------------------------------

def test_ai_status_defaults_off(client):
    headers = _connected_headers(client)
    status = client.get("/api/v1/ai/status", headers=headers).json()
    assert status["enabled"] is False
    assert status["provider"] is None
    assert status["consentRequired"] is True
    assert status["consented"] is False
    assert status["rulesAuthoritative"] is True


def test_ai_status_reflects_settings_and_consent(client, monkeypatch):
    _enable_ai(monkeypatch)
    headers = _connected_headers(client)
    client.patch("/api/v1/preferences", headers=headers, json={"aiConsent": True})
    status = client.get("/api/v1/ai/status", headers=headers).json()
    assert status["enabled"] is True
    assert status["provider"] == "mock"
    assert status["consented"] is True
    assert status["consentVersion"] == "1.0"


# --------------------------------------------------------------------------
# Analysis endpoint
# --------------------------------------------------------------------------

def test_analyze_requires_consent(client, monkeypatch):
    _enable_ai(monkeypatch)
    headers = _connected_headers(client)
    email_id = _first_email_id(client, headers)

    response = client.post(f"/api/v1/emails/{email_id}/ai/analyze", headers=headers)
    assert response.status_code == 403


def test_analyze_unavailable_when_disabled_even_with_consent(client):
    headers = _connected_headers(client)
    email_id = _first_email_id(client, headers)
    client.patch("/api/v1/preferences", headers=headers, json={"aiConsent": True})

    response = client.post(f"/api/v1/emails/{email_id}/ai/analyze", headers=headers)
    assert response.status_code == 409


def test_analyze_full_flow_mock_agrees_with_rules(client, monkeypatch):
    _enable_ai(monkeypatch)
    headers = _connected_headers(client)
    email_id = _first_email_id(client, headers)
    client.patch("/api/v1/preferences", headers=headers, json={"aiConsent": True})

    response = client.post(f"/api/v1/emails/{email_id}/ai/analyze", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["emailId"] == email_id
    assert body["provider"] == "mock"
    assert body["applied"] is False
    assert body["consensus"] is True
    assert body["aiResult"] == body["rulesResult"]
    assert body["recommended"] == body["aiResult"]
    assert body["rulesResult"]["category"] in {
        "Personal", "Work", "Academic", "Job/Career", "Finance/Billing",
        "Promotions", "Newsletters", "Notifications", "Spam",
        "Suspected Phishing", "Other",
    }


def test_analyze_never_mutates_stored_classification(client, monkeypatch):
    _enable_ai(monkeypatch)
    headers = _connected_headers(client)
    email_id = _first_email_id(client, headers)
    client.patch("/api/v1/preferences", headers=headers, json={"aiConsent": True})

    before = client.get(f"/api/v1/emails/{email_id}", headers=headers).json()["classification"]
    client.post(f"/api/v1/emails/{email_id}/ai/analyze", headers=headers)
    after = client.get(f"/api/v1/emails/{email_id}", headers=headers).json()["classification"]
    assert after == before


def test_analyze_rules_authoritative_when_ai_disagrees(client, monkeypatch):
    _enable_ai(monkeypatch)
    headers = _connected_headers(client)
    email_id = _first_email_id(client, headers)
    client.patch("/api/v1/preferences", headers=headers, json={"aiConsent": True})

    class ConflictedProvider:
        name = "mock"

        def analyze(self, input):  # noqa: ANN001, ANN201
            return AIAnalysisResult(
                category="Spam",
                priority=None,
                confidence=0.99,
                explanation="adversarial mock disagrees",
                suggested_action="Ignore",
                needs_review=True,
                provider="mock",
                provenance="conflict-fixture",
            )

    monkeypatch.setattr(ai_service, "get_provider", lambda provider_name=None: ConflictedProvider())

    response = client.post(f"/api/v1/emails/{email_id}/ai/analyze", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["consensus"] is False
    assert body["needsReview"] is True
    assert body["aiResult"]["category"] == "Spam"
    assert body["rulesResult"]["category"] != "Spam"
    assert body["recommended"]["category"] == body["rulesResult"]["category"]
    assert body["recommended"]["priority"] == body["rulesResult"]["priority"]
    assert body["recommended"]["needsReview"] is True


def test_analyze_unknown_email_404(client, monkeypatch):
    _enable_ai(monkeypatch)
    headers = _connected_headers(client)
    response = client.post("/api/v1/emails/nope/ai/analyze", headers=headers)
    assert response.status_code == 404


def test_analyze_other_users_email_404(client, monkeypatch):
    _enable_ai(monkeypatch)
    owner_headers = _connected_headers(client, email="owner@example.com")
    other_headers = _connected_headers(client, email="other@example.com")
    target = _first_email_id(client, owner_headers)
    client.patch("/api/v1/preferences", headers=other_headers, json={"aiConsent": True})

    response = client.post(f"/api/v1/emails/{target}/ai/analyze", headers=other_headers)
    assert response.status_code == 404