"""Email + classification schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from app.core.constants import CATEGORIES, PRIORITIES
from app.schemas.common import CamelModel

Priority = Literal["RED", "YELLOW", "GREEN"]
Verdict = Literal["correct", "incorrect"]


class EmailAddressOut(CamelModel):
    name: str
    address: str


class ClassificationOut(CamelModel):
    priority: Priority | None
    category: str
    confidence: float
    explanation: str
    suggested_action: str
    detected_deadline: str | None
    needs_review: bool
    classifier_version: str
    classified_at: datetime
    is_manual_override: bool = False
    feedback_verdict: Verdict | None = None


class EmailListItemOut(CamelModel):
    id: str
    account_id: str
    provider_message_id: str
    thread_id: str | None
    from_: EmailAddressOut = Field(alias="from")
    to: list[EmailAddressOut]
    subject: str
    snippet: str
    received_at: datetime
    is_unread: bool
    has_attachments: bool
    classification: ClassificationOut


class EmailOut(EmailListItemOut):
    # Full bodies are never persisted server-side; always an empty string.
    body: str = ""


class ClassificationPatchIn(CamelModel):
    category: str | None = Field(default=None)
    priority: Priority | None = None
    verdict: Verdict | None = None


class FeedbackIn(CamelModel):
    verdict: Verdict


def validate_category(category: str) -> bool:
    return category in CATEGORIES


def validate_priority(priority: str | None) -> bool:
    return priority is None or priority in PRIORITIES
