"""User preference schemas."""

from __future__ import annotations

from pydantic import Field

from app.schemas.common import CamelModel


class Notifications(CamelModel):
    email_digest: bool = True
    high_priority_push: bool = True
    review_reminders: bool = True


class PreferencesOut(CamelModel):
    default_view: str
    theme: str
    review_threshold: float
    ai_consent: bool
    notifications: Notifications
    sync_interval_minutes: int


class PreferencesPatch(CamelModel):
    default_view: str | None = None
    theme: str | None = None
    review_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    ai_consent: bool | None = None
    notifications: Notifications | None = None
    sync_interval_minutes: int | None = Field(default=None, ge=1, le=1440)
