"""Mailbox models: connected accounts, messages (metadata only) and their
classification. Full email bodies are intentionally never persisted."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.user import utcnow


def _uuid() -> str:
    return str(uuid.uuid4())


class EmailAccount(Base):
    __tablename__ = "email_accounts"
    __table_args__ = (
        UniqueConstraint("user_id", "provider", "provider_account_id", name="uq_account_identity"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(20), nullable=False, default="gmail")
    provider_account_id: Mapped[str] = mapped_column(String(320), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="connected")
    granted_scopes: Mapped[list] = mapped_column(JSON, default=list)
    # Encrypted at rest in production. Demo never stores real tokens.
    encrypted_refresh_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    encrypted_access_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    access_token_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    user: Mapped["User"] = relationship(back_populates="accounts")  # noqa: F821
    emails: Mapped[list["EmailMessage"]] = relationship(
        back_populates="account", cascade="all, delete-orphan"
    )
    sync_events: Mapped[list["SyncEvent"]] = relationship(  # noqa: F821
        back_populates="account", cascade="all, delete-orphan"
    )


class EmailMessage(Base):
    __tablename__ = "email_messages"
    __table_args__ = (
        UniqueConstraint("account_id", "provider_message_id", name="uq_message_identity"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    account_id: Mapped[str] = mapped_column(ForeignKey("email_accounts.id", ondelete="CASCADE"), index=True)
    provider_message_id: Mapped[str] = mapped_column(String(128), nullable=False)
    thread_id: Mapped[str | None] = mapped_column(String(128), nullable=True)

    from_name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    from_address: Mapped[str] = mapped_column(String(320), nullable=False, default="")
    to_json: Mapped[list] = mapped_column(JSON, default=list)
    subject: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    # Short preview only — never the full body.
    snippet: Mapped[str] = mapped_column(Text, nullable=False, default="")
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    is_unread: Mapped[bool] = mapped_column(Boolean, default=False)
    has_attachments: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    account: Mapped["EmailAccount"] = relationship(back_populates="emails")
    classification: Mapped["Classification | None"] = relationship(
        back_populates="email", cascade="all, delete-orphan", uselist=False
    )
    override: Mapped["ClassificationOverride | None"] = relationship(
        back_populates="email", cascade="all, delete-orphan", uselist=False
    )
    feedback: Mapped[list["Feedback"]] = relationship(  # noqa: F821
        back_populates="email", cascade="all, delete-orphan"
    )


class Classification(Base):
    __tablename__ = "classifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    email_id: Mapped[str] = mapped_column(
        ForeignKey("email_messages.id", ondelete="CASCADE"), unique=True, index=True
    )
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    # NULL means "not applicable" (bulk categories) — never GREEN.
    priority: Mapped[str | None] = mapped_column(String(10), nullable=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    suggested_action: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    detected_deadline: Mapped[str | None] = mapped_column(String(10), nullable=True)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    classifier_version: Mapped[str] = mapped_column(String(40), nullable=False, default="rules-1.0.0")
    classified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    email: Mapped["EmailMessage"] = relationship(back_populates="classification")


class ClassificationOverride(Base):
    """A user's manual correction of an automated classification.

    The computed result on ``Classification`` is never mutated; the effective
    values are the override when present. Deleting the override restores the
    computed result (used by "reset demo data").
    """

    __tablename__ = "classification_overrides"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    email_id: Mapped[str] = mapped_column(
        ForeignKey("email_messages.id", ondelete="CASCADE"), unique=True, index=True
    )
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    priority: Mapped[str | None] = mapped_column(String(10), nullable=True)
    verdict: Mapped[str | None] = mapped_column(String(20), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    email: Mapped["EmailMessage"] = relationship(back_populates="override")
