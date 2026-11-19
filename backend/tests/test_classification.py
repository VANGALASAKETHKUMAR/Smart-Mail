from __future__ import annotations

from tests.conftest import auth_headers, register


def _connected_headers(client, email: str = "clf@example.com") -> dict[str, str]:
    data = register(client, email=email)
    headers = auth_headers(data["accessToken"])
    client.post("/api/v1/accounts/gmail/connect", headers=headers)
    return headers


def _items(client, headers) -> list[dict]:
    return client.get("/api/v1/emails", headers=headers, params={"pageSize": 100}).json()["items"]


def _find(items: list[dict], **criteria) -> dict:
    for item in items:
        classification = item["classification"]
        if all(classification.get(k) == v for k, v in criteria.items()):
            return item
    raise AssertionError(f"no email matching {criteria}")


def test_override_to_bulk_category_forces_null_priority(client):
    headers = _connected_headers(client)
    target = _find(_items(client, headers), category="Academic", priority="RED")

    response = client.patch(
        f"/api/v1/emails/{target['id']}/classification",
        headers=headers,
        json={"category": "Promotions"},
    )
    assert response.status_code == 200
    classification = response.json()
    assert classification["category"] == "Promotions"
    assert classification["priority"] is None
    assert classification["isManualOverride"] is True
    assert classification["needsReview"] is False


def test_override_priority_only(client):
    headers = _connected_headers(client)
    target = _find(_items(client, headers), category="Academic")
    response = client.patch(
        f"/api/v1/emails/{target['id']}/classification",
        headers=headers,
        json={"priority": "YELLOW"},
    )
    assert response.status_code == 200
    assert response.json()["priority"] == "YELLOW"
    assert response.json()["category"] == "Academic"


def test_invalid_category_is_rejected(client):
    headers = _connected_headers(client)
    target = _items(client, headers)[0]
    response = client.patch(
        f"/api/v1/emails/{target['id']}/classification",
        headers=headers,
        json={"category": "NotACategory"},
    )
    assert response.status_code == 422


def test_feedback_sets_verdict_and_counts_correction(client):
    headers = _connected_headers(client)
    target = _items(client, headers)[0]

    response = client.post(
        f"/api/v1/emails/{target['id']}/feedback",
        headers=headers,
        json={"verdict": "incorrect"},
    )
    assert response.status_code == 200
    assert response.json()["feedbackVerdict"] == "incorrect"

    analytics = client.get("/api/v1/analytics", headers=headers).json()
    assert analytics["corrections"] == 1


def test_reset_demo_restores_computed_classification(client):
    headers = _connected_headers(client)
    target = _find(_items(client, headers), category="Academic", priority="RED")

    client.patch(
        f"/api/v1/emails/{target['id']}/classification",
        headers=headers,
        json={"category": "Personal", "priority": "GREEN"},
    )

    assert client.post("/api/v1/emails/reset-demo", headers=headers).status_code == 204

    restored = client.get(f"/api/v1/emails/{target['id']}", headers=headers).json()
    assert restored["classification"]["category"] == "Academic"
    assert restored["classification"]["priority"] == "RED"
    assert restored["classification"]["isManualOverride"] is False


def test_reclassify_recomputes_from_engine(client):
    headers = _connected_headers(client)
    target = _find(_items(client, headers), category="Academic", priority="RED")

    response = client.post(f"/api/v1/emails/{target['id']}/reclassify", headers=headers)
    assert response.status_code == 200
    classification = response.json()
    assert classification["category"] == target["classification"]["category"]
    assert classification["priority"] == target["classification"]["priority"]
    assert classification["isManualOverride"] is False
    assert classification["classifierVersion"] == "rules-1.0.0"


def test_reclassify_preserves_manual_override(client):
    headers = _connected_headers(client)
    target = _find(_items(client, headers), category="Academic", priority="RED")

    client.patch(
        f"/api/v1/emails/{target['id']}/classification",
        headers=headers,
        json={"category": "Promotions", "priority": "GREEN"},
    )

    response = client.post(f"/api/v1/emails/{target['id']}/reclassify", headers=headers)
    assert response.status_code == 200
    classification = response.json()
    assert classification["category"] == "Promotions"
    assert classification["priority"] is None
    assert classification["isManualOverride"] is True
    assert classification["needsReview"] is False


def test_reclassify_requires_ownership(client):
    owner = register(client, email="owner-reclass@example.com")
    other = register(client, email="other-reclass@example.com")
    ho = auth_headers(owner["accessToken"])
    hx = auth_headers(other["accessToken"])
    client.post("/api/v1/accounts/gmail/connect", headers=ho)
    target = _items(client, ho)[0]
    response = client.post(
        f"/api/v1/emails/{target['id']}/reclassify",
        headers=hx,
    )
    assert response.status_code == 404


def test_classification_requires_ownership(client):
    owner = register(client, email="owner-clf@example.com")
    other = register(client, email="other-clf@example.com")
    ho = auth_headers(owner["accessToken"])
    hx = auth_headers(other["accessToken"])
    client.post("/api/v1/accounts/gmail/connect", headers=ho)
    target = _items(client, ho)[0]
    response = client.patch(
        f"/api/v1/emails/{target['id']}/classification",
        headers=hx,
        json={"priority": "GREEN"},
    )
    assert response.status_code == 404
