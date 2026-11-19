"""Pytest fixtures.

Uses a dedicated SQLite database (recreated per test) so no real data is
touched. Environment is configured *before* importing the app so the cached
``Settings`` object picks it up.
"""

from __future__ import annotations

import os

os.environ.setdefault("DATABASE_URL", "sqlite:///./test_smartmail.db")
os.environ.setdefault("SECRET_KEY", "test-secret-key-with-enough-length-0123456789")
os.environ.setdefault("DEMO_MODE", "true")
os.environ.setdefault("ENVIRONMENT", "test")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import models  # noqa: E402,F401  (register metadata)
from app.db.base import Base  # noqa: E402
from app.db.session import engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def _clean_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture(autouse=True)
def _clean_rate_limiter():
    from app.core.ratelimit import limiter

    limiter.clear()
    yield
    limiter.clear()


@pytest.fixture
def client(_clean_db) -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


def register(client: TestClient, email: str = "student@example.com", password: str = "Password123!", name: str = "Student") -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={"displayName": name, "email": email, "password": password},
    )
    assert response.status_code == 201, response.text
    return response.json()


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def user_and_headers(client: TestClient) -> tuple[dict, dict[str, str]]:
    data = register(client)
    return data["user"], auth_headers(data["accessToken"])
