"""API router aggregation (mounted under the v1 prefix by the app)."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.routes import accounts, ai, analytics, auth, data, emails, health, preferences

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(accounts.router)
api_router.include_router(emails.router)
api_router.include_router(analytics.router)
api_router.include_router(preferences.router)
api_router.include_router(data.router)
api_router.include_router(ai.router)
