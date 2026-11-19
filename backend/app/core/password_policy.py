"""Reasonable password policy shared by registration and password reset.

Length is enforced by Pydantic (10–200) as well, but the character-class rule
lives here so the exact same policy is applied whether the password arrives via
``/auth/register`` or ``/auth/password-reset/confirm``.
"""

from __future__ import annotations

import re

PASSWORD_MIN_LENGTH = 10
PASSWORD_MAX_LENGTH = 200

_HAS_LOWER = re.compile(r"[a-z]")
_HAS_UPPER = re.compile(r"[A-Z]")
_HAS_DIGIT = re.compile(r"\d")
_HAS_SYMBOL = re.compile(r"[^A-Za-z0-9]")


def password_problems(password: str) -> list[str]:
    """Return human-readable problems (empty when the password is acceptable)."""
    problems: list[str] = []
    if not (PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH):
        problems.append(f"Password must be between {PASSWORD_MIN_LENGTH} and {PASSWORD_MAX_LENGTH} characters")
    classes = sum(
        1
        for pattern in (_HAS_LOWER, _HAS_UPPER, _HAS_DIGIT, _HAS_SYMBOL)
        if pattern.search(password)
    )
    if classes < 3:
        problems.append(
            "Password must include at least three of: uppercase letter, lowercase letter, number, symbol"
        )
    return problems


def validate_password(password: str) -> str:
    """Raise ``ValueError`` when the password does not meet the policy."""
    problems = password_problems(password)
    if problems:
        raise ValueError(" ".join(problems))
    return password