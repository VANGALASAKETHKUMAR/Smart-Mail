"""Email queries, manual classification overrides and feedback.

Filtering/sorting mirrors ``apps/web/src/lib/api.ts`` so the demo and backend
behave identically. Effective values come from the override when present.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from app.core.constants import CATEGORIES, PRIORITIES, normalize_priority
from app.models import (
    Classification,
    ClassificationOverride,
    EmailAccount,
    EmailMessage,
    Feedback,
    User,
)
from app.services import auth_service, serializers
from app.services.classification import RuleInput, classify_email
from app.services.demo_data import fixture_body

_PRIORITY_ORDER = {"RED": 0, "YELLOW": 1, "GREEN": 2}


@dataclass
class EmailQuery:
    search: str | None = None
    category: str | None = None
    priority: str | None = None  # RED | YELLOW | GREEN | N/A | all
    review_only: bool = False
    unread_only: bool = False
    sender: str | None = None
    date_from: str | None = None
    date_to: str | None = None
    sort: str = "newest"
    page: int = 1
    page_size: int = 15
    categories: tuple[str, ...] | None = None  # multi-category filter


def _effective(email: EmailMessage) -> tuple[str, str | None, bool]:
    override = email.override
    if override is not None:
        return override.category, override.priority, False
    classification = email.classification
    if classification is None:
        return "Other", None, False
    return classification.category, classification.priority, classification.needs_review


def _load_emails(db: Session, user_id: str) -> list[EmailMessage]:
    stmt = (
        select(EmailMessage)
        .join(EmailAccount, EmailMessage.account_id == EmailAccount.id)
        .where(EmailAccount.user_id == user_id, EmailAccount.status == "connected")
        .options(
            selectinload(EmailMessage.classification),
            selectinload(EmailMessage.override),
        )
    )
    return list(db.execute(stmt).scalars().all())


def _load_email(db: Session, user_id: str, email_id: str) -> EmailMessage | None:
    stmt = (
        select(EmailMessage)
        .join(EmailAccount, EmailMessage.account_id == EmailAccount.id)
        .where(
            EmailMessage.id == email_id,
            EmailAccount.user_id == user_id,
            EmailAccount.status == "connected",
        )
        .options(
            selectinload(EmailMessage.classification),
            selectinload(EmailMessage.override),
        )
    )
    return db.execute(stmt).scalar_one_or_none()


def _matches(email: EmailMessage, query: EmailQuery) -> bool:
    category, priority, needs_review = _effective(email)
    if query.categories is not None and category not in query.categories:
        return False
    if query.search:
        needle = query.search.strip().lower()
        hay = f"{email.subject} {email.from_name} {email.from_address} {email.snippet}".lower()
        if needle not in hay:
            return False
    if query.category and query.category != "all" and category != query.category:
        return False
    if query.priority and query.priority != "all":
        if query.priority == "N/A":
            if priority is not None:
                return False
        elif priority != query.priority:
            return False
    if query.review_only and not needs_review:
        return False
    if query.unread_only and not email.is_unread:
        return False
    if query.sender:
        needle = query.sender.lower()
        if needle not in email.from_address.lower() and needle not in email.from_name.lower():
            return False
    received_day = serializers.iso(email.received_at)[:10]
    if query.date_from and received_day < query.date_from:
        return False
    if query.date_to and received_day > query.date_to:
        return False
    return True


def _sort_key_newest(email: EmailMessage) -> str:
    return serializers.iso(email.received_at)


def list_emails(db: Session, user_id: str, query: EmailQuery) -> dict:
    result = [e for e in _load_emails(db, user_id) if _matches(e, query)]

    if query.sort == "oldest":
        result.sort(key=_sort_key_newest)
    elif query.sort == "confidence":
        result.sort(key=lambda e: -(e.classification.confidence if e.classification else 0.0))
    elif query.sort == "priority":
        # Stable two-pass: newest first, then priority bucket ascending.
        result.sort(key=_sort_key_newest, reverse=True)
        result.sort(key=lambda e: _PRIORITY_ORDER.get(_effective(e)[1] or "", 3))
    else:
        result.sort(key=_sort_key_newest, reverse=True)

    total = len(result)
    page_size = max(1, query.page_size)
    total_pages = max(1, -(-total // page_size))
    page = min(max(1, query.page), total_pages)
    start = (page - 1) * page_size
    items = [serializers.email_list_item_out(e, e.override) for e in result[start : start + page_size]]
    return {
        "items": items,
        "total": total,
        "page": page,
        "pageSize": page_size,
        "totalPages": total_pages,
    }


def get_email(db: Session, user_id: str, email_id: str) -> dict | None:
    email = _load_email(db, user_id, email_id)
    if email is None:
        return None
    return serializers.email_out(email, email.override)


def get_email_record(db: Session, user_id: str, email_id: str) -> EmailMessage | None:
    """Owner-scoped ORM lookup used by the AI analysis service (and reclassify)."""
    return _load_email(db, user_id, email_id)


def update_classification(
    db: Session,
    user: User,
    email_id: str,
    *,
    category: str | None,
    priority: str | None,
    priority_provided: bool,
    verdict: str | None,
) -> dict | None:
    email = _load_email(db, user.id, email_id)
    if email is None:
        return None

    current_category, current_priority, _ = _effective(email)
    new_category = category or current_category
    if new_category not in CATEGORIES:
        raise ValueError("Invalid category")

    base_priority = priority if priority_provided else current_priority
    if base_priority is not None and base_priority not in PRIORITIES:
        raise ValueError("Invalid priority")
    new_priority = normalize_priority(new_category, base_priority)

    override = email.override
    if override is None:
        override = ClassificationOverride(email_id=email.id)
        db.add(override)
    override.category = new_category
    override.priority = new_priority
    if verdict is not None:
        override.verdict = verdict
        db.add(Feedback(email_id=email.id, user_id=user.id, verdict=verdict))

    auth_service.record_audit(
        db, user.id, "classification.override", target=email.id,
        meta={"category": new_category, "priority": new_priority},
    )
    db.commit()
    db.refresh(override)
    return serializers.classification_out(email.classification, override)


def submit_feedback(db: Session, user: User, email_id: str, verdict: str) -> dict | None:
    email = _load_email(db, user.id, email_id)
    if email is None:
        return None
    category, priority, _ = _effective(email)
    override = email.override
    if override is None:
        override = ClassificationOverride(email_id=email.id)
        db.add(override)
    override.category = category
    override.priority = priority
    override.verdict = verdict
    db.add(Feedback(email_id=email.id, user_id=user.id, verdict=verdict))
    auth_service.record_audit(db, user.id, "classification.feedback", target=email.id, meta={"verdict": verdict})
    db.commit()
    db.refresh(override)
    return serializers.classification_out(email.classification, override)


def reclassify_email(db: Session, user: User, email_id: str) -> dict | None:
    """Re-run the rules engine on one message and store the computed result.

    The stored ``Classification`` row is refreshed from the engine's current
    output. Manual overrides and feedback are never touched — the effective
    values returned still come from the override when present. Demo messages
    are reclassified with their full fixture body; anything else uses the
    metadata we store (body is intentionally never persisted).
    """
    email = _load_email(db, user.id, email_id)
    if email is None:
        return None

    body = fixture_body(email.provider_message_id, email.received_at) or ""
    received_at = serializers.iso(email.received_at) or datetime.now(timezone.utc).isoformat()
    result = classify_email(
        RuleInput(
            from_name=email.from_name,
            from_address=email.from_address,
            subject=email.subject,
            snippet=email.snippet,
            body=body,
            received_at=received_at,
            has_attachments=email.has_attachments,
        ),
        received_at,
    )

    classification = email.classification
    if classification is None:
        classification = Classification(email_id=email.id)
        db.add(classification)
    classification.category = result.category
    classification.priority = result.priority
    classification.confidence = result.confidence
    classification.explanation = result.explanation
    classification.suggested_action = result.suggested_action
    classification.detected_deadline = result.detected_deadline
    classification.needs_review = result.needs_review
    classification.classifier_version = result.classifier_version

    auth_service.record_audit(
        db, user.id, "classification.reclassify", target=email.id,
        meta={"classifierVersion": result.classifier_version},
    )
    db.commit()
    db.refresh(classification)
    return serializers.classification_out(classification, email.override)


def reset_overrides(db: Session, user: User) -> None:
    email_ids = db.execute(
        select(EmailMessage.id)
        .join(EmailAccount, EmailMessage.account_id == EmailAccount.id)
        .where(EmailAccount.user_id == user.id)
    ).scalars().all()
    if email_ids:
        db.execute(delete(ClassificationOverride).where(ClassificationOverride.email_id.in_(email_ids)))
        db.execute(delete(Feedback).where(Feedback.email_id.in_(email_ids)))
    auth_service.record_audit(db, user.id, "classification.reset")
    db.commit()


def count_corrections(db: Session, user_id: str) -> int:
    stmt = (
        select(func.count(ClassificationOverride.id))
        .join(EmailMessage, ClassificationOverride.email_id == EmailMessage.id)
        .join(EmailAccount, EmailMessage.account_id == EmailAccount.id)
        .where(EmailAccount.user_id == user_id, ClassificationOverride.verdict == "incorrect")
    )
    return int(db.execute(stmt).scalar_one())


def load_user_emails(db: Session, user_id: str) -> list[EmailMessage]:
    """Public accessor used by the analytics service."""
    return _load_emails(db, user_id)


def all_user_emails_any_status(db: Session, user_id: str) -> list[EmailMessage]:
    """Every email a user owns, regardless of account connection (for export)."""
    stmt = (
        select(EmailMessage)
        .join(EmailAccount, EmailMessage.account_id == EmailAccount.id)
        .where(EmailAccount.user_id == user_id)
        .options(
            selectinload(EmailMessage.classification),
            selectinload(EmailMessage.override),
        )
        .order_by(EmailMessage.received_at.desc())
    )
    return list(db.execute(stmt).scalars().all())
