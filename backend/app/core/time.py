"""UTC datetime helpers shared across services.

Timestamps live in ``DateTime(timezone=True)`` columns. PostgreSQL returns
timezone-*aware* datetimes for those columns, while SQLite cannot store an
offset and returns *naive* values for the very same schema. Comparing the two
shapes raises ``TypeError: can't compare offset-naive and offset-aware
datetimes``.

To avoid scattered workarounds, values are normalized to aware UTC at one clear
boundary: :func:`as_utc` is applied to every datetime read back from the
database before it is compared, and every "now" value is produced by
:func:`utcnow` (aware UTC). Storage is always aware UTC; SQLite simply drops the
offset on the way in and read-back goes through :func:`as_utc` again.
"""

from __future__ import annotations

from datetime import datetime, timezone


def utcnow() -> datetime:
    """Current time as a timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def as_utc(value: datetime | None) -> datetime | None:
    """Normalize a database datetime to timezone-aware UTC.

    Naive values (as returned by SQLite for ``DateTime(timezone=True)``) are
    assumed to already be UTC and are tagged with UTC; aware values are
    converted to UTC. ``None`` passes through unchanged.
    """
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
