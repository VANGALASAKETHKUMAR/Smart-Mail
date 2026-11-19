"""Serialize ORM objects into the camelCase dictionaries the clients expect.

Keeping this in one place means the web/mobile contract is defined once and
matches `apps/web/src/lib/types.ts`.
"""

from __future__ import annotations

from datetime import datetime, timezone

from app.models import Classification, ClassificationOverride, EmailAccount, EmailMessage, User


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def classification_out(
    classification: Classification, override: ClassificationOverride | None = None
) -> dict:
    category = override.category if override else classification.category
    priority = override.priority if override else classification.priority
    needs_review = False if override else classification.needs_review
    return {
        "priority": priority,
        "category": category,
        "confidence": classification.confidence,
        "explanation": classification.explanation,
        "suggestedAction": classification.suggested_action,
        "detectedDeadline": classification.detected_deadline,
        "needsReview": needs_review,
        "classifierVersion": classification.classifier_version,
        "classifiedAt": iso(classification.classified_at),
        "isManualOverride": override is not None,
        "feedbackVerdict": override.verdict if override else None,
    }


def email_list_item_out(
    email: EmailMessage, override: ClassificationOverride | None = None
) -> dict:
    return {
        "id": email.id,
        "accountId": email.account_id,
        "providerMessageId": email.provider_message_id,
        "threadId": email.thread_id,
        "from": {"name": email.from_name, "address": email.from_address},
        "to": list(email.to_json or []),
        "subject": email.subject,
        "snippet": email.snippet,
        "receivedAt": iso(email.received_at),
        "isUnread": email.is_unread,
        "hasAttachments": email.has_attachments,
        "classification": (
            classification_out(email.classification, override) if email.classification else None
        ),
    }


def email_out(email: EmailMessage, override: ClassificationOverride | None = None) -> dict:
    data = email_list_item_out(email, override)
    data["body"] = ""  # bodies are never persisted
    return data


def account_out(account: EmailAccount) -> dict:
    return {
        "id": account.id,
        "provider": account.provider,
        "address": account.provider_account_id,
        "status": account.status,
        "grantedScopes": list(account.granted_scopes or []),
        "lastSyncedAt": iso(account.last_synced_at),
        "createdAt": iso(account.created_at),
    }


def user_out(user: User) -> dict:
    return {
        "id": user.id,
        "displayName": user.display_name,
        "email": user.email,
        "authProvider": user.auth_provider,
        "isDemo": user.is_demo,
    }


def sync_event_out(event) -> dict:  # noqa: ANN001
    return {
        "accountId": event.account_id,
        "at": iso(event.created_at),
        "status": event.status,
        "message": event.message,
        "added": event.added,
    }
