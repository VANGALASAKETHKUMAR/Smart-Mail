"""Email, classification and feedback routes."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import User
from app.schemas.common import Paginated
from app.schemas.email import (
    ClassificationOut,
    ClassificationPatchIn,
    ClassificationPredictIn,
    EmailListItemOut,
    EmailOut,
    FeedbackIn,
    MLPredictionOut,
)
from app.services import email_service, ml_classifier
from app.services.classification import RuleInput
from app.services.email_service import EmailQuery

router = APIRouter(prefix="/emails", tags=["emails"])


@router.get("", response_model=Paginated[EmailListItemOut])
def list_emails(
    search: str | None = None,
    category: str | None = None,
    priority: str | None = None,
    reviewOnly: bool = False,
    unreadOnly: bool = False,
    sender: str | None = None,
    dateFrom: str | None = None,
    dateTo: str | None = None,
    sort: str = "newest",
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=15, ge=1, le=100),
    categories: str | None = Query(default=None, description="Comma-separated category filter"),
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    query = EmailQuery(
        search=search,
        category=category,
        priority=priority,
        review_only=reviewOnly,
        unread_only=unreadOnly,
        sender=sender,
        date_from=dateFrom,
        date_to=dateTo,
        sort=sort,
        page=page,
        page_size=pageSize,
        categories=tuple(c for c in categories.split(",") if c) if categories else None,
    )
    return email_service.list_emails(db, current.id, query)


@router.post("/reset-demo", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def reset_demo(current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Response:
    email_service.reset_overrides(db, current)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/predict-classification", response_model=MLPredictionOut)
def predict_classification(
    payload: ClassificationPredictIn,
    current: User = Depends(get_current_user),
) -> dict:
    received_at = payload.received_at or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    email = RuleInput(
        from_name=payload.from_.name,
        from_address=payload.from_.address,
        subject=payload.subject,
        snippet=payload.snippet,
        body=payload.body,
        received_at=received_at,
        has_attachments=payload.has_attachments,
    )
    try:
        prediction = ml_classifier.predict(email)
    except ml_classifier.ModelNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except ml_classifier.ModelLoadError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc
    return {
        "category": prediction.category,
        "priority": prediction.priority,
        "confidence": prediction.confidence,
        "category_confidence": prediction.category_confidence,
        "priority_confidence": prediction.priority_confidence,
        "explanation": prediction.explanation,
        "suggested_action": prediction.suggested_action,
        "detected_deadline": prediction.detected_deadline,
        "needs_review": prediction.needs_review,
        "classifier_version": prediction.classifier_version,
        "classified_at": prediction.classified_at,
        "rule_category": prediction.rule_category,
        "rule_priority": prediction.rule_priority,
        "agrees_with_rules": prediction.agrees_with_rules,
    }


@router.get("/{email_id}", response_model=EmailOut)
def get_email(
    email_id: str,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    email = email_service.get_email(db, current.id, email_id)
    if email is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Email not found")
    return email


@router.get("/{email_id}/classification", response_model=ClassificationOut)
def get_classification(
    email_id: str,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    email = email_service.get_email(db, current.id, email_id)
    if email is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Email not found")
    return email["classification"]


@router.patch("/{email_id}/classification", response_model=ClassificationOut)
def update_classification(
    email_id: str,
    payload: ClassificationPatchIn,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    try:
        result = email_service.update_classification(
            db,
            current,
            email_id,
            category=payload.category,
            priority=payload.priority,
            priority_provided="priority" in payload.model_fields_set,
            verdict=payload.verdict,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Email not found")
    return result


@router.post("/{email_id}/reclassify", response_model=ClassificationOut)
def reclassify_email(
    email_id: str,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Re-run the rules engine on a message, preserving any manual override."""
    result = email_service.reclassify_email(db, current, email_id)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Email not found")
    return result


@router.post("/{email_id}/feedback", response_model=ClassificationOut)
def submit_feedback(
    email_id: str,
    payload: FeedbackIn,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    result = email_service.submit_feedback(db, current, email_id, payload.verdict)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Email not found")
    return result
