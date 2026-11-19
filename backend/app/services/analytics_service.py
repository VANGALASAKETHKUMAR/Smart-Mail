"""Dashboard summary and analytics.

Mirrors ``summarize``/``computeAnalytics`` in
``apps/web/src/lib/analytics.ts``. Bulk categories contribute to
``notApplicable`` and never to the priority counts.
"""

from __future__ import annotations

from datetime import date, datetime, timezone

from app.core.constants import CATEGORIES
from app.models import EmailMessage

_PRIORITY_KEYS = ("RED", "YELLOW", "GREEN", "N/A")


def _effective(email: EmailMessage) -> tuple[str, str | None, bool]:
    override = email.override
    if override is not None:
        return override.category, override.priority, False
    classification = email.classification
    if classification is None:
        return "Other", None, False
    return classification.category, classification.priority, classification.needs_review


def _deadline_days(deadline: str, today: date) -> int:
    try:
        target = date.fromisoformat(deadline)
    except ValueError:
        return -1
    return (target - today).days


def summarize(emails: list[EmailMessage]) -> dict:
    counts = {"RED": 0, "YELLOW": 0, "GREEN": 0}
    category_counts = {category: 0 for category in CATEGORIES}
    not_applicable = needs_review = academic = job_career = unread = 0
    deadlines: list[dict] = []
    today = datetime.now(timezone.utc).date()

    for email in emails:
        category, priority, review = _effective(email)
        category_counts[category] = category_counts.get(category, 0) + 1
        if priority:
            counts[priority] += 1
        else:
            not_applicable += 1
        if review:
            needs_review += 1
        if category == "Academic":
            academic += 1
        if category == "Job/Career":
            job_career += 1
        if email.is_unread:
            unread += 1

        classification = email.classification
        if classification and classification.detected_deadline:
            days = _deadline_days(classification.detected_deadline, today)
            if days >= 0:
                deadlines.append(
                    {
                        "emailId": email.id,
                        "subject": email.subject,
                        "from": email.from_name,
                        "deadline": classification.detected_deadline,
                        "confidence": classification.confidence,
                        "category": category,
                        "priority": priority,
                    }
                )

    deadlines.sort(key=lambda item: item["deadline"])

    return {
        "counts": counts,
        "notApplicable": not_applicable,
        "needsReview": needs_review,
        "academic": academic,
        "jobCareer": job_career,
        "total": len(emails),
        "unread": unread,
        "categoryCounts": category_counts,
        "upcomingDeadlines": deadlines[:6],
    }


def compute(emails: list[EmailMessage], corrections: int) -> dict:
    priority_distribution = []
    for key in _PRIORITY_KEYS:
        if key == "N/A":
            count = sum(1 for e in emails if _effective(e)[1] is None)
        else:
            count = sum(1 for e in emails if _effective(e)[1] == key)
        priority_distribution.append({"priority": key, "count": count})

    category_distribution = []
    for category in CATEGORIES:
        count = sum(1 for e in emails if _effective(e)[0] == category)
        category_distribution.append({"category": category, "count": count})

    by_day: dict[str, int] = {}
    for email in emails:
        day = email.received_at.date().isoformat() if email.received_at else ""
        by_day[day] = by_day.get(day, 0) + 1
    volume_by_day = [{"date": day, "count": count} for day, count in sorted(by_day.items())]

    needs_review = sum(1 for e in emails if _effective(e)[2])
    total = len(emails)

    return {
        "priorityDistribution": priority_distribution,
        "categoryDistribution": category_distribution,
        "volumeByDay": volume_by_day,
        "needsReview": needs_review,
        "corrections": corrections,
        "correctionRate": 0.0 if total == 0 else corrections / total,
        "total": total,
    }
