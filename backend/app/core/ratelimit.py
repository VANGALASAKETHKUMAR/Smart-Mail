"""Dependency-free in-process rate limiting.

Fixed-window buckets keyed by ``scope + client`` (IP for anonymous endpoints,
user id for authenticated ones). Suitable for local development and
single-instance deployments.

**Limitations (documented, deliberate)**
- Per-process: each uvicorn worker enforces its own counters. A multi-worker
  deployment multiplies the effective limit by the worker count (an NIP across
  4 workers is 4× available). A shared store (Redis) is only justified when a
  single deploy runs many workers behind one public address.
- Anonymous buckets are keyed by the client IP resolved in
  ``app/core/client_ip.py``: the direct socket peer by default, or the
  ``X-Forwarded-For`` entry appended by a trusted proxy when ``TRUSTED_PROXIES``
  is configured. Uvicorn's own proxy-header handling must be disabled
  (``--no-proxy-headers``) so the socket peer the app sees is the real one.
- Buckets are pruned on access, so memory stays bounded by concurrent active
  keys.
"""

from __future__ import annotations

import threading
import time
from collections import deque


class FixedWindowRateLimiter:
    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(
        self,
        key: str,
        limit: int,
        window_seconds: int,
    ) -> tuple[bool, int]:
        """Record one attempt for ``key``.

        Returns ``(allowed, retry_after_seconds)``. When denied,
        ``retry_after_seconds`` is how long the caller should wait before
        trying again (for the ``Retry-After`` header).
        """
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = deque()
                self._buckets[key] = bucket
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, int(now - bucket[0]) + 1)
                return False, retry_after
            bucket.append(now)
        return True, 0

    def clear(self) -> None:
        with self._lock:
            self._buckets.clear()


limiter = FixedWindowRateLimiter()