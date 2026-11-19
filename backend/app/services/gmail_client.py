"""Read-only Gmail REST client.

Only metadata is ever requested (``format=metadata``) — never full bodies, per
the project's privacy rule. Sync uses the same message shape
``EmailMessage``/``build_seed_messages`` return so the rest of the backend is
provider-agnostic.
"""

from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

_GMAIL_API = "https://gmail.googleapis.com/gmail/v1/users/me"

# Google returns quota problems as 403 with one of these reasons (429 is also
# possible). Anything else in a 403 is a genuine authorization failure.
_QUOTA_REASONS = frozenset(
    {
        "rateLimitExceeded",
        "userRateLimitExceeded",
        "quotaExceeded",
        "dailyLimitExceeded",
    }
)


class GmailAccessError(RuntimeError):
    """Raised when Gmail rejects a request.

    ``status_code`` is preserved (when available) so callers can distinguish a
    dead credential (401) from a retryable provider problem. ``retry_after`` is
    populated from the provider header for rate-limit responses.
    """

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        retry_after: int | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retry_after = retry_after


class GmailRateLimitError(GmailAccessError):
    """Gmail quota/rate limit reached (HTTP 429 or a quota 403)."""


class GmailClient:
    def __init__(self, access_token: str, client: httpx.Client | None = None) -> None:
        if not isinstance(access_token, str) or not access_token.strip():
            raise GmailAccessError("Missing Gmail access token")
        self._token = access_token
        self._owns_client = client is None
        self._client = client or httpx.Client(
            timeout=20,
            headers={"Authorization": f"Bearer {access_token}"},
        )

    @staticmethod
    def _auth_headers(access_token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {access_token}"}

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _get(self, url: str, access_token: str) -> dict[str, Any]:
        try:
            response = self._client.get(url, headers=self._auth_headers(access_token))
        except httpx.HTTPError as exc:
            raise GmailAccessError(
                "Gmail API network error; please retry."
            ) from exc

        status_code = response.status_code
        if status_code == 401:
            raise GmailAccessError("Access token rejected (HTTP 401)", status_code=401)
        if status_code == 429:
            raise GmailRateLimitError(
                "Gmail API rate limit hit (HTTP 429)",
                status_code=429,
                retry_after=_retry_after(response),
            )
        if status_code == 403:
            reasons = _error_reasons(response)
            if reasons & _QUOTA_REASONS:
                raise GmailRateLimitError(
                    "Gmail API quota exceeded (HTTP 403)",
                    status_code=403,
                    retry_after=_retry_after(response),
                )
            raise GmailAccessError("Gmail API access forbidden (HTTP 403)", status_code=403)
        if status_code >= 400:
            raise GmailAccessError(
                f"Gmail API error: HTTP {status_code}", status_code=status_code
            )

        try:
            body = response.json()
        except ValueError as exc:
            raise GmailAccessError("Gmail API returned a malformed response") from exc
        if not isinstance(body, dict):
            raise GmailAccessError("Gmail API returned an unexpected response")
        return body

    def list_message_ids(
        self,
        access_token: str,
        page_size: int | None = None,
        cap: int | None = None,
    ) -> tuple[list[str], bool]:
        """Return ``(message_ids, complete)`` from the inbox.

        Follows ``nextPageToken`` across pages until no page remains or the
        safety ``cap`` is reached. ``complete`` is ``False`` only when the cap
        stopped retrieval early — so callers can honestly report a partial
        sync instead of claiming everything was fetched. Message ids are unique
        per mailbox; ids are returned in API (most-recent-first) order.
        """
        from app.core.config import settings

        page_size = page_size or settings.gmail_sync_page_size
        cap = cap or settings.gmail_sync_cap

        ids: list[str] = []
        page_token: str | None = None
        seen_tokens: set[str] = set()
        while True:
            url = f"{_GMAIL_API}/messages?maxResults={page_size}&q=in:inbox"
            if page_token:
                url = f"{url}&pageToken={page_token}"
            data = self._get(url, access_token)
            raw_messages = data.get("messages")
            if not isinstance(raw_messages, list):
                raw_messages = []
            page_ids = [
                item["id"]
                for item in raw_messages
                if isinstance(item, dict)
                and isinstance(item.get("id"), str)
                and item["id"]
            ]
            ids.extend(page_ids)
            page_token = data.get("nextPageToken")
            if not isinstance(page_token, str) or not page_token:
                return ids, True
            if page_token in seen_tokens:
                raise GmailAccessError("Gmail API returned a non-advancing page token")
            seen_tokens.add(page_token)
            if len(ids) >= cap:
                return ids, False

    def get_message_metadata(
        self,
        message_id: str,
        access_token: str,
    ) -> dict[str, Any]:
        """Fetch metadata for one message (never the body)."""
        url = (
            f"{_GMAIL_API}/messages/{message_id}"
            "?format=metadata&metadataHeaders=From&metadataHeaders=To"
            "&metadataHeaders=Subject&metadataHeaders=Date"
        )
        data = self._get(url, access_token)
        payload = data.get("payload")
        if not isinstance(payload, dict):
            payload = {}
        headers = _header_map(payload)

        from_header = headers.get("from", "")
        name, _, address = from_header.partition("<")
        address = address.rstrip(">") if address else from_header
        to_header = headers.get("to", "")
        to_list = [
            {"name": "", "address": addr.strip().rstrip(">")}
            for addr in to_header.split(",")
            if addr.strip()
        ]

        thread_id = data.get("threadId")
        snippet = data.get("snippet")
        labels = data.get("labelIds")
        return {
            "id": message_id,
            "provider_message_id": message_id,
            "thread_id": thread_id if isinstance(thread_id, str) else None,
            "from_name": name.strip(),
            "from_address": address.strip(),
            "to": to_list,
            "subject": headers.get("subject", ""),
            "snippet": snippet if isinstance(snippet, str) else "",
            "received_at": _parse_date(headers.get("date")),
            "is_unread": isinstance(labels, list) and "UNREAD" in labels,
            "has_attachments": _has_attachments(payload),
        }


def _header_map(payload: dict[str, Any]) -> dict[str, str]:
    """Lower-cased header map, ignoring malformed entries."""
    raw = payload.get("headers")
    headers: dict[str, str] = {}
    if not isinstance(raw, list):
        return headers
    for item in raw:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        value = item.get("value")
        if isinstance(name, str) and isinstance(value, str):
            headers[name.lower()] = value
    return headers


def _error_reasons(response: httpx.Response) -> set[str]:
    """Collect Google error ``reason`` values from a response body."""
    try:
        body = response.json()
    except ValueError:
        return set()
    if not isinstance(body, dict):
        return set()
    reasons: set[str] = set()
    error = body.get("error")
    if isinstance(error, dict):
        errors = error.get("errors")
        if isinstance(errors, list):
            for item in errors:
                if isinstance(item, dict) and isinstance(item.get("reason"), str):
                    reasons.add(item["reason"])
        status = error.get("status")
        if isinstance(status, str):
            reasons.add(status)
    return reasons


def _retry_after(response: httpx.Response) -> int | None:
    value = response.headers.get("Retry-After")
    if value is None:
        return None
    try:
        return max(0, int(value))
    except ValueError:
        return None


def _parse_date(value: str | None) -> datetime:
    if not isinstance(value, str) or not value:
        return datetime.now(timezone.utc)
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return datetime.now(timezone.utc)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _has_attachments(payload: dict[str, Any]) -> bool:
    filename = payload.get("filename")
    if isinstance(filename, str) and filename:
        return True
    parts = payload.get("parts")
    if not isinstance(parts, list):
        return False
    for part in parts:
        if isinstance(part, dict) and _has_attachments(part):
            return True
    return False