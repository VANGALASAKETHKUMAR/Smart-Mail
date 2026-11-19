"""AI orchestration: consent gating, provider dispatch, and rules-fallback merge.

The stored classification (computed by the explainable rules engine) is always
authoritative. AI analysis is advisory: on disagreement the rules result wins,
the message is flagged for review, and nothing is written to the mailbox.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import User
from app.services.ai.providers import (
    AIAnalysisInput,
    AIAnalysisResult,
    AIUnavailableError,
    ConsentRequiredError,
    get_provider,
)
from app.services import auth_service, email_service, serializers
from app.services.demo_data import fixture_body


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _rules_snapshot(classification) -> dict:  # noqa: ANN001
    """Advisory-only mirror of the engine-computed classification (camelCase)."""
    if classification is None:
        return {
            "category": "Other",
            "priority": None,
            "confidence": 0.0,
            "explanation": "No stored rules result.",
            "suggestedAction": "Review the message.",
            "detectedDeadline": None,
            "needsReview": True,
        }
    return {
        "category": classification.category,
        "priority": classification.priority,
        "confidence": classification.confidence,
        "explanation": classification.explanation,
        "suggestedAction": classification.suggested_action,
        "detectedDeadline": classification.detected_deadline,
        "needsReview": classification.needs_review,
    }


def _ai_snapshot(result: AIAnalysisResult) -> dict:
    return {
        "category": result.category,
        "priority": result.priority,
        "confidence": result.confidence,
        "explanation": result.explanation,
        "suggestedAction": result.suggested_action,
        "detectedDeadline": result.detected_deadline,
        "needsReview": result.needs_review,
    }


def ai_status(db: Session, user: User) -> dict:
    prefs = auth_service.ensure_preferences(db, user)
    db.commit()
    return {
        "enabled": settings.ai_enabled,
        "provider": settings.ai_provider if settings.ai_enabled else None,
        "consentRequired": True,
        "consentVersion": settings.ai_consent_version,
        "consented": prefs.ai_consent,
        "strictSchemaValidation": True,
        "metadataOnly": True,
        "rulesAuthoritative": True,
    }


def analyze_email_with_ai(db: Session, user: User, email_id: str) -> dict | None:
    """Run one explicit AI analysis for a single message.

    Returns ``None`` when the message is not owned/visible. Raises
    :class:`ConsentRequiredError` / :class:`AIUnavailableError` instead of
    sending anything when the request is not authorized.
    """
    email = email_service.get_email_record(db, user.id, email_id)
    if email is None:
        return None

    prefs = auth_service.ensure_preferences(db, user)
    if not prefs.ai_consent:
        raise ConsentRequiredError("AI processing requires explicit user consent")

    if not settings.ai_enabled:
        raise AIUnavailableError("AI analysis is disabled for this build")

    provider = get_provider(settings.ai_provider)

    received_at = serializers.iso(email.received_at) or _iso_now()
    body = fixture_body(email.provider_message_id, email.received_at) or ""
    ai = provider.analyze(
        AIAnalysisInput(
            from_name=email.from_name,
            from_address=email.from_address,
            subject=email.subject,
            snippet=email.snippet,
            body=body,
            received_at=received_at,
            has_attachments=email.has_attachments,
        )
    )

    rules = _rules_snapshot(email.classification)
    consensus = (
        ai.category == rules["category"]
        and ai.priority == rules["priority"]
        and ai.detected_deadline == rules["detectedDeadline"]
    )
    recommended = _ai_snapshot(ai) if consensus else {**rules, "needsReview": True}
    needs_review = (not consensus) or rules["needsReview"] or ai.needs_review

    auth_service.record_audit(
        db,
        user.id,
        "ai.analyze",
        target=email_id,
        meta={"provider": ai.provider, "consensus": consensus},
    )
    db.commit()

    return {
        "emailId": email.id,
        "provider": ai.provider,
        "provenance": ai.provenance,
        "applied": False,
        "consensus": consensus,
        "needsReview": needs_review,
        "rulesResult": rules,
        "aiResult": _ai_snapshot(ai),
        "recommended": recommended,
        "generatedAt": _iso_now(),
    }