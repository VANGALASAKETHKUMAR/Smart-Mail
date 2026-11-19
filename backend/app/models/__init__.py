"""ORM models. Importing this package registers all tables on ``Base.metadata``
so Alembic autogenerate and ``create_all`` see them."""

from app.db.base import Base
from app.models.engagement import (
    AuditEvent,
    ConsentRecord,
    Feedback,
    OAuthState,
    SyncEvent,
    UserPreferences,
    UserSession,
)
from app.models.mail import Classification, ClassificationOverride, EmailAccount, EmailMessage
from app.models.user import User, utcnow

__all__ = [
    "Base",
    "User",
    "EmailAccount",
    "EmailMessage",
    "Classification",
    "ClassificationOverride",
    "Feedback",
    "UserPreferences",
    "ConsentRecord",
    "AuditEvent",
    "OAuthState",
    "SyncEvent",
    "UserSession",
    "utcnow",
]
