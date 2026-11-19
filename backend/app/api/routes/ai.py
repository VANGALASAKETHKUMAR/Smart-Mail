"""AI status + explicit single-email analysis routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, rate_limited
from app.db.session import get_db
from app.models import User
from app.schemas.ai import AIAnalysisOut, AIStatusOut
from app.services.ai import (
    AIUnavailableError,
    ConsentRequiredError,
    ai_status,
    analyze_email_with_ai,
)

router = APIRouter(tags=["ai"])


@router.get("/ai/status", response_model=AIStatusOut)
def get_ai_status(
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return ai_status(db, current)


@router.post("/emails/{email_id}/ai/analyze", response_model=AIAnalysisOut)
def analyze_email(
    email_id: str,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(rate_limited("ai-analyze", 10, 60, authenticated=True)),
) -> dict:
    """Run a one-off, advisory AI analysis. Never writes to the mailbox or to
    stored classifications; the rules engine remains authoritative."""
    try:
        result = analyze_email_with_ai(db, current, email_id)
    except ConsentRequiredError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except AIUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Email not found")
    return result