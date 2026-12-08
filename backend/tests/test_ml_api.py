from __future__ import annotations

import joblib
import pytest

from app.services import ml_classifier
from app.services.ml_classifier import MLPrediction, ML_MODEL_VERSION
from tests.conftest import auth_headers, register


def _prediction() -> MLPrediction:
    return MLPrediction(
        category="Academic",
        priority="RED",
        confidence=0.91,
        category_confidence=0.95,
        priority_confidence=0.91,
        explanation="ML predicts Academic with 95% confidence and RED with 91% confidence.",
        suggested_action="Review now and act before the stated deadline.",
        detected_deadline="2026-03-03",
        needs_review=False,
        classifier_version=ML_MODEL_VERSION,
        classified_at="2026-03-01T09:00:00Z",
        rule_category="Academic",
        rule_priority="RED",
        agrees_with_rules=True,
    )


@pytest.fixture(autouse=True)
def _clear_model_cache():
    ml_classifier.clear_model_cache()
    yield
    ml_classifier.clear_model_cache()


def test_predict_classification_requires_auth(client):
    response = client.post(
        "/api/v1/emails/predict-classification",
        json={"from": {"address": "registrar@northfield.edu"}},
    )
    assert response.status_code == 401


def test_predict_classification_returns_advisory_prediction(client, monkeypatch):
    captured = {}

    def fake_predict(email, path=None):
        captured["email"] = email
        return _prediction()

    monkeypatch.setattr(ml_classifier, "predict", fake_predict)
    data = register(client)
    headers = auth_headers(data["accessToken"])

    response = client.post(
        "/api/v1/emails/predict-classification",
        headers=headers,
        json={
            "from": {"name": "Registrar", "address": "registrar@northfield.edu"},
            "subject": "Assignment deadline",
            "snippet": "Due soon",
            "body": "Submit the assignment in 2 days.",
            "receivedAt": "2026-03-01T09:00:00Z",
            "hasAttachments": True,
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["category"] == "Academic"
    assert body["priority"] == "RED"
    assert body["confidence"] == 0.91
    assert body["categoryConfidence"] == 0.95
    assert body["priorityConfidence"] == 0.91
    assert body["detectedDeadline"] == "2026-03-03"
    assert body["needsReview"] is False
    assert body["classifierVersion"] == ML_MODEL_VERSION
    assert body["ruleCategory"] == "Academic"
    assert body["rulePriority"] == "RED"
    assert body["agreesWithRules"] is True

    email = captured["email"]
    assert email.from_name == "Registrar"
    assert email.from_address == "registrar@northfield.edu"
    assert email.subject == "Assignment deadline"
    assert email.snippet == "Due soon"
    assert email.body == "Submit the assignment in 2 days."
    assert email.received_at == "2026-03-01T09:00:00Z"
    assert email.has_attachments is True


def test_predict_classification_rejects_missing_sender(client):
    data = register(client)
    response = client.post(
        "/api/v1/emails/predict-classification",
        headers=auth_headers(data["accessToken"]),
        json={"subject": "No sender"},
    )
    assert response.status_code == 422


def test_predict_classification_returns_503_when_model_is_missing(client, monkeypatch, tmp_path):
    monkeypatch.setattr(
        ml_classifier,
        "resolve_model_path",
        lambda path=None: tmp_path / "missing.joblib",
    )
    data = register(client)

    response = client.post(
        "/api/v1/emails/predict-classification",
        headers=auth_headers(data["accessToken"]),
        json={"from": {"address": "registrar@northfield.edu"}},
    )

    assert response.status_code == 503
    assert "ML model not found" in response.json()["detail"]


def test_predict_classification_returns_500_for_broken_artifact(client, monkeypatch, tmp_path):
    model_path = tmp_path / "broken.joblib"
    joblib.dump({"version": ML_MODEL_VERSION}, model_path)
    monkeypatch.setattr(ml_classifier, "resolve_model_path", lambda path=None: model_path)
    data = register(client)

    response = client.post(
        "/api/v1/emails/predict-classification",
        headers=auth_headers(data["accessToken"]),
        json={"from": {"address": "registrar@northfield.edu"}},
    )

    assert response.status_code == 500
    assert "missing keys" in response.json()["detail"]
