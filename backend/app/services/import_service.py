"""Synchronise a real Gmail inbox (read-only) into SmartMail.

Classification runs through the same Phase 4 rules engine used for the demo
seeds. Only metadata is stored — full bodies are never persisted.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Classification, EmailAccount, EmailMessage
from app.services.classification import RuleInput, classify_email
from app.services.gmail_client import GmailClient
from app.services.serializers import iso


def new_gmail_messages(
    db: Session,
    account: EmailAccount,
    client: GmailClient,
    access_token: str,
    page_size: int | None = None,
    cap: int | None = None,
    classify: bool = True,
) -> dict:
    """Import unseen Gmail messages, classify each, store metadata only.

    Returns ``{"added": int, "complete": bool}``. ``complete`` is ``False``
    when the configured sync cap stopped pagination before the mailbox was
    fully read — callers must never report a full sync in that case.
    Idempotent: messages already stored (or seen earlier in this run) are
    skipped, so repeated ids never create duplicate records.
    """
    known = set(
        db.execute(
            select(EmailMessage.provider_message_id).where(EmailMessage.account_id == account.id)
        ).scalars().all()
    )

    ids, complete = client.list_message_ids(access_token, page_size=page_size, cap=cap)
    added = 0
    seen: set[str] = set()
    for message_id in ids:
        if message_id in known or message_id in seen:
            continue
        seen.add(message_id)
        meta = client.get_message_metadata(message_id, access_token)
        received_at = meta["received_at"] or datetime.now(timezone.utc)
        message = EmailMessage(
            account_id=account.id,
            provider_message_id=meta["provider_message_id"],
            thread_id=meta["thread_id"],
            from_name=meta["from_name"],
            from_address=meta["from_address"],
            to_json=meta["to"],
            subject=meta["subject"],
            snippet=meta["snippet"],
            received_at=received_at,
            is_unread=meta["is_unread"],
            has_attachments=meta["has_attachments"],
        )
        db.add(message)
        db.flush()
        if classify:
            _classify_message(db, message, meta)
        added += 1
    db.flush()
    return {"added": added, "complete": complete}


def _classify_message(db: Session, message: EmailMessage, meta: dict) -> None:
    received_at = iso(message.received_at) or datetime.now(timezone.utc).isoformat()
    result = classify_email(
        RuleInput(
            from_name=meta["from_name"],
            from_address=meta["from_address"],
            subject=meta["subject"],
            snippet=meta["snippet"],
            # Gmail metadata never includes full bodies by design; the rules
            # engine degrades gracefully to subject+snippet.
            body="",
            received_at=received_at,
            has_attachments=meta["has_attachments"],
        ),
        received_at,
    )
    db.add(
        Classification(
            email_id=message.id,
            category=result.category,
            priority=result.priority,
            confidence=result.confidence,
            explanation=result.explanation,
            suggested_action=result.suggested_action,
            detected_deadline=result.detected_deadline,
            needs_review=result.needs_review,
            classifier_version=result.classifier_version,
        )
    )