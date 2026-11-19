"""AI analysis route schemas."""

from __future__ import annotations

from app.schemas.common import CamelModel


class AIStatusOut(CamelModel):
    enabled: bool
    provider: str | None = None
    consent_required: bool
    consent_version: str
    consented: bool
    strict_schema_validation: bool
    metadata_only: bool
    rules_authoritative: bool


class AIResultOut(CamelModel):
    category: str
    priority: str | None = None
    confidence: float
    explanation: str
    suggested_action: str
    detected_deadline: str | None = None
    needs_review: bool


class AIAnalysisOut(CamelModel):
    email_id: str
    provider: str
    provenance: str = ""
    applied: bool
    consensus: bool
    needs_review: bool
    rules_result: AIResultOut
    ai_result: AIResultOut
    recommended: AIResultOut
    generated_at: str