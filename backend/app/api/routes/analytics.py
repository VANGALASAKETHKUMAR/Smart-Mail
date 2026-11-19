"""Dashboard summary + analytics routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import User
from app.schemas.analytics import AnalyticsOut, DashboardSummaryOut
from app.services import analytics_service, email_service

router = APIRouter(tags=["analytics"])


@router.get("/analytics/summary", response_model=DashboardSummaryOut)
def summary(current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    emails = email_service.load_user_emails(db, current.id)
    return analytics_service.summarize(emails)


@router.get("/analytics", response_model=AnalyticsOut)
def analytics(current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    emails = email_service.load_user_emails(db, current.id)
    corrections = email_service.count_corrections(db, current.id)
    return analytics_service.compute(emails, corrections)
