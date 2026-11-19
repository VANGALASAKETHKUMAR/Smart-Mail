"""Authentication schemas."""

from __future__ import annotations

from pydantic import EmailStr, Field, field_validator

from app.core.password_policy import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH, validate_password
from app.schemas.common import CamelModel


class RegisterIn(CamelModel):
    display_name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(
        min_length=PASSWORD_MIN_LENGTH,
        max_length=PASSWORD_MAX_LENGTH,
        description="10-200 characters incl. at least three of upper/lower/digit/symbol",
    )

    @field_validator("password")
    @classmethod
    def _password_meets_policy(cls, value: str) -> str:
        return validate_password(value)


class LoginIn(CamelModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class PasswordResetIn(CamelModel):
    email: EmailStr


class PasswordResetConfirmIn(CamelModel):
    token: str = Field(min_length=16, max_length=256)
    password: str = Field(
        min_length=PASSWORD_MIN_LENGTH,
        max_length=PASSWORD_MAX_LENGTH,
        description="10-200 characters incl. at least three of upper/lower/digit/symbol",
    )

    @field_validator("password")
    @classmethod
    def _password_meets_policy(cls, value: str) -> str:
        return validate_password(value)


class UserOut(CamelModel):
    id: str
    display_name: str
    email: str
    auth_provider: str
    is_demo: bool


class TokenOut(CamelModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
