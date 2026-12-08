"""Application configuration loaded from environment variables / `.env`."""

from __future__ import annotations

import ipaddress
from functools import lru_cache

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Explicitly accepted environment names (lower-case). Anything else is treated
# as production-like so an unknown/ambiguous value can never silently enable
# development defaults. See ``Settings.production_like``.
KNOWN_ENVIRONMENTS = frozenset({"development", "test", "staging", "production"})


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "SmartMail AI"
    api_v1_prefix: str = "/api/v1"
    environment: str = "development"

    database_url: str = "sqlite:///./smartmail.db"

    secret_key: str = "dev-insecure-change-me-please-set-a-32-byte-plus-secret"
    jwt_algorithm: str = "HS256"
    # Documented access-token lifetime. Sessions are server-side objects (see
    # app/services/session_service.py) bound to the JWT ``jti`` claim, so any
    # token can be revoked at logout or password change before it naturally
    # expires.
    access_token_expire_minutes: int = 720

    # Password-reset tokens (opaque, single-use nonces) expire after this long.
    password_reset_token_ttl_minutes: int = 30

    # In-process fixed-window rate limiting. No external dependency and NOT
    # distributed: each process keeps its own counters, so multi-worker
    # deployments enforce limits per worker (documented in docs/).
    rate_limit_enabled: bool = True

    # Comma-separated IPs/CIDR ranges of proxies we operate (e.g.
    # "10.0.0.0/8,192.168.1.10"). Forwarded IP headers (X-Forwarded-For) are
    # only honored when the direct socket peer is one of these. Empty (the
    # default) means "no trusted proxy": forwarded headers are ignored and the
    # direct peer address is used. See app/core/client_ip.py and docs/.
    trusted_proxies: str = ""

    cors_origins: str = "http://localhost:5173"

    demo_mode: bool = True

    google_client_id: str = ""
    google_client_secret: str = ""
    # OAuth callback lands on the web app, which forwards the code to the
    # backend JSON endpoint (`POST /accounts/gmail/callback`). Google requires
    # this exact value to be registered on the OAuth client.
    google_redirect_uri: str = "http://localhost:5173/oauth/gmail/callback"

    gmail_readonly_scope: str = "https://www.googleapis.com/auth/gmail.readonly"
    # OAuth state is a signed, single-use, DB-backed nonce. This bounds how long
    # the consent round-trip may take before the state is rejected.
    google_oauth_state_ttl_minutes: int = 10
    # Refresh the access token this many seconds before it actually expires so
    # a request never starts with a token that dies mid-flight.
    gmail_access_token_skew_seconds: int = 60

    # Read-only Gmail sync bounds. `messages.list` pages at `gmail_sync_page_size`
    # messages; a sync never fetches more than `gmail_sync_cap` message ids so a
    # single run is bounded and honest about partial results.
    gmail_sync_page_size: int = 50
    gmail_sync_cap: int = 500

    # 32-byte (url-safe base64) Fernet key for encrypting refresh tokens at
    # rest. Auto-derived from SECRET_KEY when not set (dev only).
    token_encryption_key: str = ""
    # Retired Fernet keys kept for *decryption* after a key rotation
    # (comma-separated, base64). New writes always use TOKEN_ENCRYPTION_KEY.
    token_encryption_keys: str = ""

    # Phase 6: AI analysis adapter. Off by default; no external provider is
    # active in this build — when enabled, `ai_provider` selects the local
    # deterministic "mock" adapter (never leaves this process).
    ai_enabled: bool = False
    ai_provider: str = "mock"
    ai_consent_version: str = "1.0"

    ml_model_path: str = "models/mail_classifier.joblib"
    ml_review_threshold: float = 0.55

    @field_validator("environment", mode="before")
    @classmethod
    def _normalize_environment(cls, value: object) -> object:
        """Trim and lower-case the environment name before validation.

        Handles ``Production``, ``PRODUCTION``, `` production `` and similar
        spellings so they all reach the same production-like protections.
        """
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("ml_review_threshold")
    @classmethod
    def _validate_ml_review_threshold(cls, value: float) -> float:
        if not 0 <= value <= 1:
            raise ValueError("ML_REVIEW_THRESHOLD must be between 0 and 1")
        return value

    @field_validator("trusted_proxies")
    @classmethod
    def _validate_trusted_proxies(cls, value: str) -> str:
        """Reject malformed proxy entries loudly instead of silently ignoring them."""
        for entry in value.split(","):
            entry = entry.strip()
            if not entry:
                continue
            try:
                ipaddress.ip_network(entry, strict=False)
            except ValueError as exc:
                raise ValueError(
                    "TRUSTED_PROXIES entries must be IP addresses or CIDR ranges "
                    f"(invalid entry: {entry!r})"
                ) from exc
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def google_configured(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def token_encryption_key_list(self) -> list[str]:
        return [key.strip() for key in self.token_encryption_keys.split(",") if key.strip()]

    @property
    def is_development(self) -> bool:
        return self.environment == "development"

    @property
    def is_test(self) -> bool:
        return self.environment == "test"

    @property
    def is_staging(self) -> bool:
        return self.environment == "staging"

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def is_debug(self) -> bool:
        """Development/test: zero-config demo defaults and dev-only routes."""
        return self.environment in {"development", "test"}

    @property
    def production_like(self) -> bool:
        """Whether production-grade safeguards apply.

        Deliberately fail-closed: staging and any *unknown or ambiguous* value
        (including typos such as ``prodution``) are treated as production-like,
        so they can never silently boot with development defaults.
        """
        return not self.is_debug

    @property
    def trusted_proxy_networks(
        self,
    ) -> list[ipaddress.IPv4Network | ipaddress.IPv6Network]:
        networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
        for entry in self.trusted_proxies.split(","):
            entry = entry.strip()
            if not entry:
                continue
            networks.append(ipaddress.ip_network(entry, strict=False))
        return networks

    @model_validator(mode="after")
    def _production_safety(self) -> "Settings":
        """Refuse to boot in a non-development environment with insecure defaults.

        Development/test keep the zero-config demo defaults; production,
        staging, and any unknown/ambiguous environment require explicitly
        configured secrets and real integrations.
        """
        if not self.production_like:
            return self
        problems: list[str] = []
        if self.demo_mode:
            problems.append("DEMO_MODE must be false outside development")
        if not self.secret_key or self.secret_key.startswith("dev-") or len(self.secret_key) < 32:
            problems.append("SECRET_KEY must be a strong, non-default value outside development")
        if not self.token_encryption_key:
            problems.append("TOKEN_ENCRYPTION_KEY must be set explicitly outside development")
        if not self.google_configured:
            problems.append("GOOGLE_CLIENT_ID/GOOGLE_CLIENT_SECRET are required outside development")
        if not self.rate_limit_enabled:
            problems.append("RATE_LIMIT_ENABLED must be true outside development")
        if self.database_url == "sqlite:///./smartmail.db":
            problems.append("DATABASE_URL must be set to a real database outside development")
        if problems:
            raise ValueError("Unsafe production configuration: " + "; ".join(problems))
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
