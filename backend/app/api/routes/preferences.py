"""User preference routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import ConsentRecord, User
from app.schemas.preferences import PreferencesOut, PreferencesPatch
from app.services import auth_service, serializers
from app.services.auth_service import ensure_preferences

router = APIRouter(prefix="/preferences", tags=["preferences"])

_CONSENT_VERSION = "1.0"


def _preferences_out(prefs) -> dict:  # noqa: ANN001
    return {
        "defaultView": prefs.default_view,
        "theme": prefs.theme,
        "reviewThreshold": prefs.review_threshold,
        "aiConsent": prefs.ai_consent,
        "notifications": prefs.notifications,
        "syncIntervalMinutes": prefs.sync_interval_minutes,
    }


@router.get("", response_model=PreferencesOut)
def get_preferences(current: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    prefs = ensure_preferences(db, current)
    db.commit()
    return _preferences_out(prefs)


@router.patch("", response_model=PreferencesOut)
def update_preferences(
    payload: PreferencesPatch,
    current: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    prefs = ensure_preferences(db, current)
    fields = payload.model_dump(exclude_unset=True)
    if "default_view" in fields:
        prefs.default_view = fields["default_view"]
    if "theme" in fields:
        prefs.theme = fields["theme"]
    if "review_threshold" in fields:
        prefs.review_threshold = fields["review_threshold"]
    if "sync_interval_minutes" in fields:
        prefs.sync_interval_minutes = fields["sync_interval_minutes"]
    if "notifications" in fields and fields["notifications"] is not None:
        prefs.notifications = fields["notifications"]
    if "ai_consent" in fields and fields["ai_consent"] is not None:
        prefs.ai_consent = fields["ai_consent"]
        db.add(
            ConsentRecord(
                user_id=current.id,
                consent_type="ai_processing",
                version=_CONSENT_VERSION,
                granted=bool(fields["ai_consent"]),
            )
        )
    auth_service.record_audit(db, current.id, "preferences.update", meta={"fields": list(fields)})
    db.commit()
    db.refresh(prefs)
    return _preferences_out(prefs)
