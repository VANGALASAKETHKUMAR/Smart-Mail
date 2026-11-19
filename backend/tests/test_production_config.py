"""Task 3: production startup guard — unsafe config must refuse to boot.

Batch 3 (D2) adds fail-closed normalization: environment names are trimmed and
lower-cased, and any unknown/ambiguous value is treated as production-like.
"""

from __future__ import annotations

import asyncio

import pytest

from app.core.config import KNOWN_ENVIRONMENTS, Settings


def _prod_overrides(**kwargs) -> dict[str, str]:
    base = {
        "ENVIRONMENT": "production",
        "DEMO_MODE": "false",
        "SECRET_KEY": "a-strong-random-secret-that-is-32-plus-chars-000000000000",
        "TOKEN_ENCRYPTION_KEY": "base64-32-byte-key-for-token-encryption-00000000",
        "GOOGLE_CLIENT_ID": "client-abc.apps.googleusercontent.com",
        "GOOGLE_CLIENT_SECRET": "client-secret",
        "RATE_LIMIT_ENABLED": "true",
        "DATABASE_URL": "postgresql://app:pass@db-host/smartmail",
    }
    base.update(kwargs)
    return base


def _unsafe_overrides(**kwargs) -> dict[str, str]:
    """Development-grade defaults that must never boot a production-like env."""
    base = {
        "DEMO_MODE": "true",
        "SECRET_KEY": "dev-insecure-change-me-please-set-a-32-byte-plus-secret",
        "TOKEN_ENCRYPTION_KEY": "",
        "GOOGLE_CLIENT_ID": "",
        "GOOGLE_CLIENT_SECRET": "",
        "RATE_LIMIT_ENABLED": "true",
        "DATABASE_URL": "sqlite:///./smartmail.db",
    }
    base.update(kwargs)
    return base


def _settings(environment: str, **overrides) -> Settings:
    data = _prod_overrides()
    data["ENVIRONMENT"] = environment
    data.update(overrides)
    return Settings(_env_file=None, **data)


def _unsafe_settings(environment: str, **overrides) -> Settings:
    data = _unsafe_overrides()
    data["ENVIRONMENT"] = environment
    data.update(overrides)
    return Settings(_env_file=None, **data)



def test_production_passes_when_fully_configured():
    settings = Settings(_env_file=None, **_prod_overrides())
    assert settings.environment == "production"
    assert settings.demo_mode is False


def test_production_rejects_each_unsafe_default():
    cases: dict[str, dict[str, str]] = {
        "demo_mode": {"DEMO_MODE": "true"},
        "dev_secret": {"SECRET_KEY": "dev-insecure-change-me-please-set-a-32-byte-plus-secret"},
        "missing_token_key": {"TOKEN_ENCRYPTION_KEY": ""},
        "rate_limits_off": {"RATE_LIMIT_ENABLED": "false"},
        "default_sqlite": {"DATABASE_URL": "sqlite:///./smartmail.db"},
        "missing_google": {"GOOGLE_CLIENT_ID": ""},
    }
    expected = {
        "demo_mode": "DEMO_MODE must be false",
        "dev_secret": "SECRET_KEY must be a strong",
        "missing_token_key": "TOKEN_ENCRYPTION_KEY must be set",
        "rate_limits_off": "RATE_LIMIT_ENABLED must be true",
        "default_sqlite": "DATABASE_URL must be set to a real database",
        "missing_google": "GOOGLE_CLIENT_ID/GOOGLE_CLIENT_SECRET are required",
    }
    for name, overrides in cases.items():
        with pytest.raises(ValueError, match="Unsafe production configuration") as excinfo:
            Settings(_env_file=None, **_prod_overrides(**overrides))
        message = str(excinfo.value)
        assert expected[name] in message, message
        # Values of secrets must never appear in the error message.
        assert "000000000000" not in message
        assert "client-secret" not in message


def test_development_keeps_zero_config_demo_defaults():
    settings = Settings(
        _env_file=None,
        ENVIRONMENT="development",
        DEMO_MODE="true",
        SECRET_KEY="dev-insecure-change-me-please-set-a-32-byte-plus-secret",
    )
    assert settings.demo_mode is True


def test_known_environments_are_explicit():
    assert KNOWN_ENVIRONMENTS == {"development", "test", "staging", "production"}


@pytest.mark.parametrize(
    "value",
    ["production", "Production", "PRODUCTION", "  production  ", "ProDucTion\t"],
)
def test_production_spellings_get_production_protections(value):
    with pytest.raises(ValueError, match="Unsafe production configuration"):
        _unsafe_settings(value)
    # The fully configured variant boots, and the name is normalized.
    settings = _settings(value)
    assert settings.environment == "production"
    assert settings.is_production is True


@pytest.mark.parametrize("value", ["staging", "Staging", "STAGING", " staging "])
def test_staging_spellings_get_production_protections(value):
    with pytest.raises(ValueError, match="Unsafe production configuration"):
        _unsafe_settings(value)
    settings = _settings(value)
    assert settings.environment == "staging"
    assert settings.is_staging is True
    assert settings.production_like is True


@pytest.mark.parametrize("value", ["prodution", "prod-local", "qa", "sandbox", "preview", ""])
def test_unknown_environment_is_fail_closed(value):
    """A typo or ambiguous value must not silently use development defaults."""
    with pytest.raises(ValueError, match="Unsafe production configuration"):
        _unsafe_settings(value)
    # With full production config it boots but is still treated as production.
    settings = _settings(value)
    assert settings.production_like is True
    assert settings.is_debug is False


@pytest.mark.parametrize(
    "value", ["development", "Development", "DEVELOPMENT", "  Development ", "test", " Test "]
)
def test_development_and_test_keep_zero_config_defaults(value):
    settings = _unsafe_settings(value)
    assert settings.is_debug is True
    assert settings.production_like is False
    assert settings.demo_mode is True


def test_environment_lowercases_and_trims():
    assert _settings("  ProDUCTION  ").environment == "production"


def test_trusted_proxies_rejects_malformed_entries():
    with pytest.raises(ValueError, match="TRUSTED_PROXIES"):
        Settings(_env_file=None, ENVIRONMENT="development", TRUSTED_PROXIES="not-an-ip")


def test_trusted_proxies_accepts_ip_and_cidr():
    settings = Settings(
        _env_file=None,
        ENVIRONMENT="development",
        TRUSTED_PROXIES="10.0.0.0/8, 192.168.1.10, 2001:db8::/32",
    )
    assert len(settings.trusted_proxy_networks) == 3


def _run_lifespan(monkeypatch, environment: str) -> list[str]:
    import app.db.session as db_session_module
    import app.main as main_module

    calls: list[str] = []
    monkeypatch.setattr(db_session_module, "init_db", lambda: calls.append("init"))
    monkeypatch.setattr(main_module.settings, "environment", environment)

    async def _run() -> None:
        async with main_module.lifespan(main_module.app):
            pass

    asyncio.run(_run())
    return calls


def test_lifespan_skips_db_creation_in_production(monkeypatch):
    assert _run_lifespan(monkeypatch, "production") == []


def test_lifespan_skips_db_creation_in_staging(monkeypatch):
    assert _run_lifespan(monkeypatch, "staging") == []


def test_lifespan_skips_db_creation_for_unknown_environment(monkeypatch):
    assert _run_lifespan(monkeypatch, "prodution") == []


@pytest.mark.parametrize("environment", ["development", "test"])
def test_lifespan_creates_db_in_development_and_test(monkeypatch, environment):
    assert _run_lifespan(monkeypatch, environment) == ["init"]