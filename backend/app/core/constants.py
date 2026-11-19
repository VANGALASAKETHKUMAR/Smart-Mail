"""Shared domain constants — the single source of truth for categories and
priorities. Mirrors `apps/web/src/lib/types.ts`; keep the two in sync."""

from __future__ import annotations

CATEGORIES: tuple[str, ...] = (
    "Personal",
    "Work",
    "Academic",
    "Job/Career",
    "Finance/Billing",
    "Promotions",
    "Newsletters",
    "Notifications",
    "Spam",
    "Suspected Phishing",
    "Other",
)

PRIORITIES: tuple[str, ...] = ("RED", "YELLOW", "GREEN")

# Categories excluded from normal priority totals. Their priority is always
# ``None`` ("not applicable"), never GREEN.
BULK_CATEGORIES: tuple[str, ...] = (
    "Promotions",
    "Newsletters",
    "Spam",
    "Suspected Phishing",
)

CLASSIFIER_VERSION = "rules-1.0.0"
REVIEW_THRESHOLD = 0.55


def is_bulk_category(category: str) -> bool:
    return category in BULK_CATEGORIES


def normalize_priority(category: str, priority: str | None) -> str | None:
    """Bulk categories never carry a priority. ``None`` = not applicable."""
    if is_bulk_category(category):
        return None
    return priority
