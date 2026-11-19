"""Replaceable AI analysis adapter (Phase 6).

Only a local, deterministic **mock** provider exists in this build. No external
service is ever contacted; email content never leaves the process until a real,
approved provider is selected (deferred decision).

The rules engine remains authoritative: AI output is advisory, validated against
a strict schema, and can never change mailbox or classification state on its own.
"""

from app.services.ai.providers import (
    AIAnalysisInput,
    AIAnalysisResult,
    AIProvider,
    AIUnavailableError,
    ConsentRequiredError,
    MockAIProvider,
    get_provider,
)
from app.services.ai.service import ai_status, analyze_email_with_ai

__all__ = [
    "AIAnalysisInput",
    "AIAnalysisResult",
    "AIProvider",
    "AIUnavailableError",
    "ConsentRequiredError",
    "MockAIProvider",
    "ai_status",
    "analyze_email_with_ai",
    "get_provider",
]