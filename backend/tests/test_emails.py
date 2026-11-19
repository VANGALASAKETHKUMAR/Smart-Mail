from __future__ import annotations

from app.services.demo_data import SEEDS
from tests.conftest import auth_headers, register


def _connected_headers(client, email: str = "reader@example.com") -> dict[str, str]:
    data = register(client, email=email)
    headers = auth_headers(data["accessToken"])
    client.post("/api/v1/accounts/gmail/connect", headers=headers)
    return headers


def _all_items(client, headers) -> list[dict]:
    return client.get("/api/v1/emails", headers=headers, params={"pageSize": 100}).json()["items"]


def test_filter_by_category(client):
    headers = _connected_headers(client)
    body = client.get("/api/v1/emails", headers=headers, params={"category": "Promotions", "pageSize": 100}).json()
    assert body["total"] > 0
    assert all(item["classification"]["category"] == "Promotions" for item in body["items"])


def test_bulk_priority_filter_and_null_priority(client):
    headers = _connected_headers(client)
    body = client.get("/api/v1/emails", headers=headers, params={"priority": "N/A", "pageSize": 100}).json()
    assert body["total"] > 0
    assert all(item["classification"]["priority"] is None for item in body["items"])


def test_never_green_for_bulk_categories(client):
    headers = _connected_headers(client)
    items = _all_items(client, headers)
    bulk = {
        "Promotions",
        "Newsletters",
        "Spam",
        "Suspected Phishing",
    }
    for item in items:
        classification = item["classification"]
        if classification["category"] in bulk:
            assert classification["priority"] is None


def test_unread_filter(client):
    headers = _connected_headers(client)
    body = client.get("/api/v1/emails", headers=headers, params={"unreadOnly": True, "pageSize": 100}).json()
    assert body["total"] > 0
    assert all(item["isUnread"] for item in body["items"])


def test_search_matches_subject(client):
    headers = _connected_headers(client)
    body = client.get("/api/v1/emails", headers=headers, params={"search": "interview", "pageSize": 100}).json()
    assert body["total"] >= 1
    assert any("interview" in item["subject"].lower() for item in body["items"])


def test_pagination_metadata(client):
    headers = _connected_headers(client)
    body = client.get("/api/v1/emails", headers=headers, params={"page": 1, "pageSize": 5}).json()
    assert len(body["items"]) == 5
    assert body["total"] == len(SEEDS)
    assert body["totalPages"] == -(-len(SEEDS) // 5)
    assert body["page"] == 1


def test_sort_priority_puts_high_first(client):
    headers = _connected_headers(client)
    body = client.get("/api/v1/emails", headers=headers, params={"sort": "priority", "pageSize": 100}).json()
    priorities = [item["classification"]["priority"] for item in body["items"]]
    order = {"RED": 0, "YELLOW": 1, "GREEN": 2, None: 3}
    assert priorities == sorted(priorities, key=lambda p: order[p])


def test_get_unknown_email_returns_404(client):
    headers = _connected_headers(client)
    assert client.get("/api/v1/emails/does-not-exist", headers=headers).status_code == 404


def test_email_detail_does_not_expose_body(client):
    headers = _connected_headers(client)
    item = _all_items(client, headers)[0]
    detail = client.get(f"/api/v1/emails/{item['id']}", headers=headers).json()
    assert detail["body"] == ""
