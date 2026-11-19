"""AI provider contract, strict output schema, and the local mock adapter.

The mock adapter is a deterministic stand-in that re-uses the explainable rules
engine. It exists so every layer of the AI pipeline (schema validation, consent
gating, fallback semantics) is testable without any external credentials.
"""

from __future__ import annotations

from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.constants import CATEGORIES, PRIORITIES
from app.services.classification import RuleInput, classify_email

CATEGORY_LITERAL = Literal[  # noqa: UP006
    "Personal",
    "Work",
    "Academic",
    "Job/Career",
    "Finance/Billing",
    "Promotions",
    "Newsletters",
    "Notifications",
    "Spam",
    "Suspected Phishing",
    "Other",
]

PRIORITY_LITERAL = Literal["RED", "YELLOW", "GREEN", None]  # noqa: UP006


class AIUnavailableError(Exception):
    """Raised when the AI adapter is disabled or no provider is provisioned."""


class ConsentRequiredError(Exception):
    """Raised when the owner has not granted AI-processing consent."""


class AIAnalysisInput(BaseModel):
    """The minimum metadata we are willing to share with an AI provider.

    Full message bodies are never persisted and are only included here for the
    local mock (which does not leave the process).
    """

    model_config = ConfigDict(extra="forbid")

    from_name: str = ""
    from_address: str = ""
    subject: str = ""
    snippet: str = ""
    body: str = ""
    received_at: str = ""
    has_attachments: bool = False


class AIAnalysisResult(BaseModel):
    """Strict, validated output contract a provider MUST satisfy.

    ``extra="forbid"`` guarantees a provider can never smuggle extra fields past
    the boundary, e.g. instructions or free-form text the client might render
    unsafely.
    """

    model_config = ConfigDict(extra="forbid")

    category: CATEGORY_LITERAL
    priority: PRIORITY_LITERAL
    confidence: float = Field(ge=0.0, le=1.0)
    explanation: str = Field(min_length=0, max_length=500)
    suggested_action: str = Field(min_length=0, max_length=500)
    detected_deadline: str | None = None
    needs_review: bool = False
    provider: str = "unknown"
    provenance: str = ""

    @field_validator("category")
    @classmethod
    def _category_must_be_known(cls, value: str) -> str:  # noqa: ANN202
        if value not in CATEGORIES:
            raise ValueError(f"Unknown category: {value}")
        return value

    @field_validator("priority")
    @classmethod
    def _priority_must_be_known(cls, value: str | None) -> str | None:  # noqa: ANN202
        if value is not None and value not in PRIORITIES:
            raise ValueError(f"Unknown priority: {value}")
        return value


class AIProvider(Protocol):
    name: str

    def analyze(self, input: AIAnalysisInput) -> AIAnalysisResult:  # noqa: A002
        """Return a strict-validated analysis for the given email metadata."""
        ...


class MockAIProvider:
    """Deterministic local provider. Echoes the explainable rules engine so the
    advisory result is always auditable and stable across runs."""

    name: str = "mock"

    def __init__(self, provenance: str = "mock-local-rules-engine") -> None:
        self._provenance = provenance

    def analyze(self, input: AIAnalysisInput) -> AIAnalysisResult:  # noqa: A002
        received_at = input.received_at or "1970-01-01T00:00:00Z"
        result = classify_email(
            RuleInput(
                from_name=input.from_name,
                from_address=input.from_address,
                subject=input.subject,
                snippet=input.snippet,
                body=input.body,
                received_at=received_at,
                has_attachments=input.has_attachments,
            ),
            received_at,
        )
        return AIAnalysisResult(
            category=result.category,
            priority=result.priority,
            confidence=result.confidence,
            explanation=result.explanation,
            suggested_action=result.suggested_action,
            detected_deadline=result.detected_deadline,
            needs_review=result.needs_review,
            provider=self.name,
            provenance=self._provenance,
        )


_PROVIDERS: dict[str, type[MockAIProvider]] = {"mock": MockAIProvider}


def get_provider(name: str | None = None) -> AIProvider:
    """Return an active provider or raise if AI is off / not provisioned.

    Only the offline mock exists today; a real provider would be added here
    behind the same protocol after the (deferred) provider decision.
    """
    chosen = name or "mock"
    provider_type = _PROVIDERS.get(chosen)
    if provider_type is None:
        raise AIUnavailableError(f"AI provider '{chosen}' is not provisioned")
    return provider_type()