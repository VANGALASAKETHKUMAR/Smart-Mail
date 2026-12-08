"""Advisory ML classifier for email category and priority prediction."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import joblib

from app.core.config import settings
from app.core.constants import CATEGORIES, is_bulk_category
from app.services.classification import RuleInput, classify_email, detect_deadline

ML_MODEL_VERSION = "ml-1.0.0"
FEATURE_VERSION = "ml-features-1.0.0"
PRIORITY_LABELS = ("RED", "YELLOW", "GREEN", "NONE")
_REQUIRED_ARTIFACT_KEYS = frozenset(
    {"version", "feature_version", "category_model", "priority_model", "categories", "priorities"}
)
_BACKEND_ROOT = Path(__file__).resolve().parents[2]


class ModelNotFoundError(FileNotFoundError):
    pass


class ModelLoadError(ValueError):
    pass


@dataclass(frozen=True)
class MLPrediction:
    category: str
    priority: str | None
    confidence: float
    category_confidence: float
    priority_confidence: float
    explanation: str
    suggested_action: str
    detected_deadline: str | None
    needs_review: bool
    classifier_version: str
    classified_at: str
    rule_category: str
    rule_priority: str | None
    agrees_with_rules: bool


def resolve_model_path(path: str | None = None) -> Path:
    raw = path or settings.ml_model_path
    candidate = Path(raw).expanduser()
    return candidate if candidate.is_absolute() else _BACKEND_ROOT / candidate


def model_is_available(path: str | None = None) -> bool:
    return resolve_model_path(path).exists()


@lru_cache(maxsize=4)
def load_model(path: str | None = None) -> dict:
    model_path = resolve_model_path(path)
    if not model_path.exists():
        raise ModelNotFoundError(
            f"ML model not found at {model_path}. Run `python scripts/train_mail_classifier.py` from the backend directory."
        )
    artifact = joblib.load(model_path)
    if not isinstance(artifact, dict):
        raise ModelLoadError("ML model artifact must be a dictionary")
    missing = _REQUIRED_ARTIFACT_KEYS - artifact.keys()
    if missing:
        raise ModelLoadError(f"ML model artifact is missing keys: {', '.join(sorted(missing))}")
    if artifact.get("version") != ML_MODEL_VERSION:
        raise ModelLoadError("ML model version is incompatible with this classifier")
    if artifact.get("feature_version") != FEATURE_VERSION:
        raise ModelLoadError("ML model feature version is incompatible with this classifier")
    return artifact


def clear_model_cache() -> None:
    load_model.cache_clear()


def build_feature_text(email: RuleInput) -> str:
    domain = email.from_address.rsplit("@", 1)[-1].lower() if "@" in email.from_address else ""
    local = email.from_address.rsplit("@", 1)[0].lower() if "@" in email.from_address else email.from_address.lower()
    name_tokens = re.sub(r"[^a-z0-9]+", "_", email.from_name.lower()).strip("_")
    domain_tokens = re.sub(r"[^a-z0-9]+", "_", domain).strip("_")
    local_tokens = re.sub(r"[^a-z0-9]+", "_", local).strip("_")

    deadline = detect_deadline(f"{email.subject} {email.body}", email.received_at)
    deadline_tokens: list[str] = []
    if deadline.iso:
        days = _days_until_iso(deadline.iso, email.received_at)
        bucket = "red" if days <= 3 else "yellow" if days <= 7 else "green"
        deadline_tokens = [f"feature_has_deadline feature_deadline_{bucket}"]
    elif deadline.ambiguous:
        deadline_tokens = ["feature_ambiguous_deadline"]

    parts = [
        f"sender_name_{name_tokens}",
        f"sender_domain_{domain_tokens}",
        f"sender_local_{local_tokens}",
        "subject",
        email.subject,
        "subject",
        email.subject,
        "snippet",
        email.snippet,
        "body",
        email.body,
        *deadline_tokens,
    ]
    return " ".join(part for part in parts if part)


def _days_until_iso(deadline: str, received_at: str) -> int:
    try:
        target = datetime.fromisoformat(deadline.replace("Z", "+00:00")).date()
        base = datetime.fromisoformat(received_at.replace("Z", "+00:00")).date()
    except ValueError:
        return 999
    return (target - base).days


def _probability_for(model, text: str, label: str) -> float:
    classes = list(getattr(model, "classes_", []))
    if label not in classes:
        return 0.0
    index = classes.index(label)
    return float(model.predict_proba([text])[0][index])


def _suggested_action(priority: str | None) -> str:
    if priority == "RED":
        return "Review now and act before the stated deadline."
    if priority == "YELLOW":
        return "Review this message and plan a response."
    if priority == "GREEN":
        return "Review when convenient."
    return "No action required; review only if you are interested."


def predict(email: RuleInput, path: str | None = None) -> MLPrediction:
    artifact = load_model(path)
    text = build_feature_text(email)

    category = str(artifact["category_model"].predict([text])[0])
    if category not in CATEGORIES:
        raise ModelLoadError(f"ML model returned an unknown category: {category}")
    priority_label = str(artifact["priority_model"].predict([text])[0])
    if priority_label not in PRIORITY_LABELS:
        raise ModelLoadError(f"ML model returned an unknown priority: {priority_label}")

    priority = None if priority_label == "NONE" else priority_label
    if is_bulk_category(category):
        priority = None

    category_confidence = round(_probability_for(artifact["category_model"], text, category), 4)
    priority_confidence = round(_probability_for(artifact["priority_model"], text, priority_label), 4)
    confidence = round(min(category_confidence, priority_confidence), 4)

    rules = classify_email(email)
    deadline = detect_deadline(f"{email.subject} {email.body}", email.received_at)
    agrees = category == rules.category and priority == rules.priority
    threshold = float(artifact.get("review_threshold", settings.ml_review_threshold))
    needs_review = confidence < threshold or not agrees

    priority_text = priority or "no priority"
    explanation = f"ML predicts {category} with {category_confidence:.0%} confidence and {priority_text} with {priority_confidence:.0%} confidence."
    if not agrees:
        explanation += f" This differs from the rules result ({rules.category}, {rules.priority or 'no priority'}), so a manual decision is recommended."

    return MLPrediction(
        category=category,
        priority=priority,
        confidence=confidence,
        category_confidence=category_confidence,
        priority_confidence=priority_confidence,
        explanation=explanation,
        suggested_action=_suggested_action(priority),
        detected_deadline=deadline.iso,
        needs_review=needs_review,
        classifier_version=str(artifact["version"]),
        classified_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        rule_category=rules.category,
        rule_priority=rules.priority,
        agrees_with_rules=agrees,
    )
