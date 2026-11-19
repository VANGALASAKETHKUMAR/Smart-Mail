"""Analytics + dashboard schemas."""

from __future__ import annotations

from app.schemas.common import CamelModel


class UpcomingDeadlineOut(CamelModel):
    email_id: str
    subject: str
    from_: str
    deadline: str
    confidence: float
    category: str
    priority: str | None


class DashboardSummaryOut(CamelModel):
    # Keys are priority codes: RED / YELLOW / GREEN.
    counts: dict[str, int]
    not_applicable: int
    needs_review: int
    academic: int
    job_career: int
    total: int
    unread: int
    category_counts: dict[str, int]
    upcoming_deadlines: list[UpcomingDeadlineOut]


class PriorityDistributionItem(CamelModel):
    priority: str
    count: int


class CategoryDistributionItem(CamelModel):
    category: str
    count: int


class VolumeByDayItem(CamelModel):
    date: str
    count: int


class AnalyticsOut(CamelModel):
    priority_distribution: list[PriorityDistributionItem]
    category_distribution: list[CategoryDistributionItem]
    volume_by_day: list[VolumeByDayItem]
    needs_review: int
    corrections: int
    correction_rate: float
    total: int
