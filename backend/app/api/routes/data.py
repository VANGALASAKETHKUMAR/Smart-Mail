"""User data control: export and delete (privacy rights)."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import EmailAccount, User
from app.services import account_service, auth_service, email_service, serializers
from app.services.auth_service import ensure_preferences

router = APIRouter(prefix="/data", tags=["data"])


@router.get("/export")
def export_data(current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Response:
    prefs = ensure_preferences(db, current)
    accounts = account_service.list_accounts(db, current.id)
    emails = email_service.all_user_emails_any_status(db, current.id)
    payload = {
        "exportedAt": datetime.now(timezone.utc).isoformat(),
        "user": serializers.user_out(current),
        "preferences": {
            "defaultView": prefs.default_view,
            "theme": prefs.theme,
            "reviewThreshold": prefs.review_threshold,
            "aiConsent": prefs.ai_consent,
            "notifications": prefs.notifications,
            "syncIntervalMinutes": prefs.sync_interval_minutes,
        },
        "accounts": [serializers.account_out(a) for a in accounts],
        "emails": [serializers.email_out(e, e.override) for e in emails],
    }
    body = json.dumps(payload, indent=2, default=str)
    auth_service.record_audit(db, current.id, "data.export")
    db.commit()
    return Response(content=body, media_type="application/json")


@router.delete("", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def delete_all_data(current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Response:
    """Delete all mailbox data for the user. The account itself is retained."""
    db.execute(delete(EmailAccount).where(EmailAccount.user_id == current.id))
    prefs = ensure_preferences(db, current)
    prefs.default_view = "priority"
    prefs.theme = "light"
    prefs.review_threshold = 0.55
    prefs.ai_consent = False
    prefs.notifications = {"emailDigest": True, "highPriorityPush": True, "reviewReminders": True}
    prefs.sync_interval_minutes = 30
    auth_service.record_audit(db, current.id, "data.delete")
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
