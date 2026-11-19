"""At-rest encryption for OAuth refresh tokens with key-versioned ciphertext.

Real tokens are never stored in plaintext: they are wrapped with Fernet
(AES-128-CBC + HMAC). The active encrypting key is ``TOKEN_ENCRYPTION_KEY``;
local development falls back to a key deterministically derived from
``SECRET_KEY`` so the demo keeps working with zero setup.

Ciphertext is stored as ``k{version}:{fernet}`` where ``version`` is a short
fingerprint of the key that encrypted it. Rotating the key (adding the old one
to ``TOKEN_ENCRYPTION_KEYS``) therefore keeps every stored token decryptable —
nothing becomes silently unreadable. Legacy ciphertext written before
versioning (no ``k...:`` header) is still decrypted with whichever ring key
fits, so upgrading does not lock out existing refresh tokens.
"""

from __future__ import annotations

import base64
import hashlib
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings


def _material(raw: str) -> bytes:
    return hashlib.sha256(raw.encode()).digest()


def _fernet_from_raw(raw: str) -> Fernet:
    return Fernet(base64.urlsafe_b64encode(_material(raw)))


def _fingerprint(raw: str) -> str:
    return hashlib.sha256(_material(raw)).hexdigest()[:8]


def _active_raw() -> str:
    return settings.token_encryption_key or hashlib.sha256(settings.secret_key.encode()).hexdigest()


def _ring() -> dict[str, Fernet]:
    """Active key first, then retired keys from ``TOKEN_ENCRYPTION_KEYS``."""
    active_raw = _active_raw()
    ring: dict[str, Fernet] = {}
    ring[_fingerprint(active_raw)] = _fernet_from_raw(active_raw)
    for retiree in settings.token_encryption_key_list:
        if retiree == active_raw or _fingerprint(retiree) in ring:
            continue
        ring[_fingerprint(retiree)] = _fernet_from_raw(retiree)
    return ring


def _split_version(ciphertext: str) -> tuple[str | None, str]:
    if not ciphertext.startswith("k"):
        return None, ciphertext
    rest = ciphertext[1:]
    if ":" not in rest:
        return None, ciphertext
    version, value = rest.split(":", 1)
    if not version or not value:
        return None, ciphertext
    return version, value


def encrypt_token(token: str) -> str:
    """Encrypt any OAuth secret (refresh or short-lived access token)."""
    if not token:
        return ""
    active_raw = _active_raw()
    fernet = _fernet_from_raw(active_raw)
    return f"k{_fingerprint(active_raw)}:{fernet.encrypt(token.encode()).decode()}"


def decrypt_token(ciphertext: str | None) -> str | None:
    """Decrypt a stored token, or ``None`` when it cannot be decrypted.

    ``None`` is returned for garbage, ciphertext encrypted with an unknown
    retired key, and any other decryption failure — callers must treat it as a
    "reconnect needed" signal, never as a silent fallback.
    """
    if not ciphertext:
        return None
    version, value = _split_version(ciphertext)
    ring = _ring()
    if version is not None and version in ring:
        candidates: list[Any] = [ring[version]]
    else:
        # Legacy (no header) or unknown version: try every key still trusted.
        candidates = list(ring.values())
    for fernet in candidates:
        try:
            return fernet.decrypt(value.encode()).decode()
        except (InvalidToken, ValueError):
            continue
    return None


# Backwards-compatible names: refresh tokens were the first (and originally
# only) secret stored this way, and existing ciphertext is identical.
encrypt_refresh_token = encrypt_token
decrypt_refresh_token = decrypt_token