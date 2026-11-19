"""Fictional demo dataset.

Canonical source: ``packages/shared/fixtures/demo-emails.json`` (generated
from ``apps/web/src/lib/demo-data.ts``). The backend seeds its demo mailbox
from this single file so the web demo and the backend demo are the same
dataset.

The fixture stores relative day offsets and templated bodies
(``{{longdate:n}}`` / ``{{isodate:n}}``); both the TypeScript and Python
loaders expand them the same way so the demo always looks fresh regardless of
the current date. Contains **no real** people, addresses or messages.

Classification is computed at seed time by the Phase 4 rules engine (see
``app/services/classification.py``); the fixture's ``expected`` labels are
asserted against the engine by the parity tests.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.services.classification import ClassificationResult, RuleInput, classify_email

DEMO_ACCOUNT_ADDRESS = "demo.student@smartmail.demo"
GMAIL_SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]

_FIXTURE_PATH = Path(__file__).resolve().parents[3] / "packages" / "shared" / "fixtures" / "demo-emails.json"


@dataclass(frozen=True)
class _Seed:
    """One fixture email plus the classification the engine computes for it."""

    id: str
    provider_message_id: str
    thread_id: str | None
    from_name: str
    from_address: str
    to: list[dict]
    subject: str
    snippet: str
    body: str
    days_ago: int
    hour: int
    minute: int
    unread: bool
    attachments: bool
    expected_category: str
    expected_priority: str | None
    classification: ClassificationResult

    @property
    def category(self) -> str:
        return self.classification.category

    @property
    def priority(self) -> str | None:
        return self.classification.priority

    @property
    def needs_review(self) -> bool:
        return self.classification.needs_review


def _longdate(value: datetime) -> str:
    return f"{value.day} {value.strftime('%B')} {value.year}"


def _expand_body(body: str, base: datetime) -> str:
    """Expand ``{{longdate:n}}`` and ``{{isodate:n}}`` tokens relative to base."""

    def _replace(match: re.Match[str]) -> str:
        token = match.group(1)
        prefix, raw = token.split(":", 1)
        offset = int(raw)
        target = base + timedelta(days=offset)
        if prefix == "longdate":
            return _longdate(target)
        return target.date().isoformat()

    return re.sub(r"\{\{([a-z]+:-?\d+)\}\}", _replace, body)


def _load_fixture() -> dict:
    if not _FIXTURE_PATH.exists():
        raise FileNotFoundError(
            f"Shared demo fixture missing at {_FIXTURE_PATH}. "
            "Run `npx vite-node scripts/emit-demo-fixture.mts` from apps/web to regenerate it."
        )
    return json.loads(_FIXTURE_PATH.read_text(encoding="utf-8"))


def _classify(email: dict, received_at: datetime, base: datetime) -> ClassificationResult:
    return classify_email(
        RuleInput(
            from_name=email["from"]["name"],
            from_address=email["from"]["address"],
            subject=email["subject"],
            snippet=email.get("snippet", ""),
            body=_expand_body(email["body"], base),
            received_at=received_at.isoformat(),
            has_attachments=bool(email.get("hasAttachments", False)),
        ),
        received_at.isoformat(),
    )


def _build_seeds(now: datetime) -> list[_Seed]:
    data = _load_fixture()
    base = now.replace(hour=0, minute=0, second=0, microsecond=0)
    seeds: list[_Seed] = []
    for email in data["emails"]:
        offset = int(email["receivedAtOffsetDays"])
        hour = int(email["hour"])
        minute = int(email["minute"])
        received_at = (base - timedelta(days=max(0, -offset))).replace(hour=hour, minute=minute)
        classification = _classify(email, received_at, base)
        seeds.append(
            _Seed(
                id=email["id"],
                provider_message_id=email["providerMessageId"],
                thread_id=email["threadId"],
                from_name=email["from"]["name"],
                from_address=email["from"]["address"],
                to=email["to"],
                subject=email["subject"],
                snippet=email["snippet"],
                body=_expand_body(email["body"], base),
                days_ago=max(0, -offset),
                hour=hour,
                minute=minute,
                unread=bool(email["isUnread"]),
                attachments=bool(email["hasAttachments"]),
                expected_category=email["expected"]["category"],
                expected_priority=email["expected"]["priority"],
                classification=classification,
            )
        )
    return seeds


# Materialized once per process. Dates are relative, so the data stays fresh.
SEEDS: list[_Seed] = _build_seeds(datetime.now(timezone.utc))


def fixture_body(provider_message_id: str, received_at: datetime) -> str | None:
    """Return the canonical (token-expanded) body of a seeded message.

    Demo message bodies are never persisted; reclassification needs the same
    content the rules engine classified at seed time. Tokens are re-expanded
    relative to the message's own received-at date so a reclassify is stable.
    """
    data = _load_fixture()
    for email in data["emails"]:
        if email["providerMessageId"] == provider_message_id:
            base = received_at.replace(hour=0, minute=0, second=0, microsecond=0)
            return _expand_body(email["body"], base)
    return None


def build_seed_messages(now: datetime | None = None) -> list[dict]:
    """Materialize seeds into message dicts with absolute timestamps.

    ``body`` is included because the classifier needs it; it is used in memory
    only and is never persisted to ``email_messages``.
    """
    now = now or datetime.now(timezone.utc)
    base = now.replace(hour=0, minute=0, second=0, microsecond=0)
    data = _load_fixture()
    messages: list[dict] = []
    for email in data["emails"]:
        offset = int(email["receivedAtOffsetDays"])
        received_at = (now - timedelta(days=max(0, -offset))).replace(
            hour=int(email["hour"]), minute=int(email["minute"]), second=0, microsecond=0
        )
        classification = _classify(email, received_at, base)
        messages.append(
            {
                "id": email["id"],
                "provider_message_id": email["providerMessageId"],
                "thread_id": email["threadId"],
                "from_name": email["from"]["name"],
                "from_address": email["from"]["address"],
                "to": email["to"],
                "subject": email["subject"],
                "snippet": email["snippet"],
                "body": _expand_body(email["body"], base),
                "received_at": received_at,
                "is_unread": bool(email["isUnread"]),
                "has_attachments": bool(email["hasAttachments"]),
                "category": classification.category,
                "priority": classification.priority,
                "confidence": classification.confidence,
                "explanation": classification.explanation,
                "suggested_action": classification.suggested_action,
                "detected_deadline": classification.detected_deadline,
                "needs_review": classification.needs_review,
                "classifier_version": classification.classifier_version,
            }
        )
    return messages