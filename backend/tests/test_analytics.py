from __future__ import annotations

from app.core.constants import CATEGORIES
from app.services.demo_data import SEEDS
from tests.conftest import auth_headers, register


def _connected_headers(client, email: str = "stats@example.com") -> dict[str, str]:
    data = register(client, email=email)
    headers = auth_headers(data["accessToken"])
    client.post("/api/v1/accounts/gmail/connect", headers=headers)
    return headers


def test_summary_totals_match_dataset(client):
    headers = _connected_headers(client)
    summary = client.get("/api/v1/analytics/summary", headers=headers).json()

    assert summary["total"] == len(SEEDS)
    assert summary["notApplicable"] == sum(1 for s in SEEDS if s.priority is None)
    assert summary["needsReview"] == sum(1 for s in SEEDS if s.needs_review)
    assert summary["counts"]["RED"] == sum(1 for s in SEEDS if s.priority == "RED")
    assert summary["counts"]["YELLOW"] == sum(1 for s in SEEDS if s.priority == "YELLOW")
    assert summary["counts"]["GREEN"] == sum(1 for s in SEEDS if s.priority == "GREEN")
    assert summary["academic"] == sum(1 for s in SEEDS if s.category == "Academic")
    assert summary["jobCareer"] == sum(1 for s in SEEDS if s.category == "Job/Career")


def test_summary_category_counts_sum_to_total(client):
    headers = _connected_headers(client)
    summary = client.get("/api/v1/analytics/summary", headers=headers).json()
    assert sum(summary["categoryCounts"].values()) == summary["total"]


def test_upcoming_deadlines_sorted(client):
    headers = _connected_headers(client)
    summary = client.get("/api/v1/analytics/summary", headers=headers).json()
    deadlines = [item["deadline"] for item in summary["upcomingDeadlines"]]
    assert deadlines == sorted(deadlines)
    assert len(deadlines) <= 6


def test_analytics_distributions_sum_to_total(client):
    headers = _connected_headers(client)
    analytics = client.get("/api/v1/analytics", headers=headers).json()
    assert analytics["total"] == len(SEEDS)
    assert sum(item["count"] for item in analytics["priorityDistribution"]) == len(SEEDS)
    assert sum(item["count"] for item in analytics["categoryDistribution"]) == len(SEEDS)
    assert [item["priority"] for item in analytics["priorityDistribution"]] == ["RED", "YELLOW", "GREEN", "N/A"]
    assert [item["category"] for item in analytics["categoryDistribution"]] == list(CATEGORIES)


def test_analytics_empty_when_not_connected(client):
    data = register(client, email="empty@example.com")
    headers = auth_headers(data["accessToken"])
    analytics = client.get("/api/v1/analytics", headers=headers).json()
    assert analytics["total"] == 0
    assert analytics["correctionRate"] == 0.0
