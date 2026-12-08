from __future__ import annotations

import joblib
import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.constants import CATEGORIES
from app.services.classification import RuleInput
from app.services.ml_classifier import (
    FEATURE_VERSION,
    ML_MODEL_VERSION,
    PRIORITY_LABELS,
    ModelLoadError,
    ModelNotFoundError,
    build_feature_text,
    load_model,
    predict,
    resolve_model_path,
)
from app.services.ml_data import build_synthetic_examples, load_fixture_examples
from app.services.ml_training import evaluate_examples, train


class _FakeModel:
    def __init__(self, labels: tuple[str, ...], chosen: str) -> None:
        self.classes_ = list(labels)
        self.chosen = chosen
        self.probabilities = [0.94 if label == chosen else 0.02 for label in labels]

    def predict(self, texts: list[str]) -> list[str]:
        return [self.chosen for _ in texts]

    def predict_proba(self, texts: list[str]) -> list[list[float]]:
        return [list(self.probabilities) for _ in texts]


def _artifact(category: str = "Academic", priority: str = "RED", **overrides) -> dict:
    artifact = {
        "version": ML_MODEL_VERSION,
        "feature_version": FEATURE_VERSION,
        "category_model": _FakeModel(CATEGORIES, category),
        "priority_model": _FakeModel(PRIORITY_LABELS, priority),
        "categories": list(CATEGORIES),
        "priorities": list(PRIORITY_LABELS),
        "review_threshold": 0.55,
    }
    artifact.update(overrides)
    return artifact


def _save_artifact(tmp_path, artifact: dict | None = None, name: str = "classifier.joblib") -> str:
    path = tmp_path / name
    joblib.dump(artifact if artifact is not None else _artifact(), path)
    return str(path)


def _email() -> RuleInput:
    return RuleInput(
        from_name="Northfield Registrar",
        from_address="registrar@northfield.edu",
        subject="Assignment 3 submission deadline",
        body="The assignment submission deadline is in 2 days. Please review the grading notes.",
        received_at="2026-03-01T09:00:00Z",
    )


@pytest.fixture(autouse=True)
def _clear_model_cache():
    load_model.cache_clear()
    yield
    load_model.cache_clear()


def test_resolve_model_path_uses_backend_root_for_relative_paths():
    assert resolve_model_path("models/mail_classifier.joblib").is_absolute()
    assert resolve_model_path("models/mail_classifier.joblib").name == "mail_classifier.joblib"


def test_build_feature_text_includes_sender_and_deadline_features():
    features = build_feature_text(_email())
    assert "sender_domain_northfield_edu" in features
    assert "sender_name_northfield_registrar" in features
    assert "feature_has_deadline" in features
    assert "feature_deadline_red" in features


def test_predict_agrees_with_rules_and_scopes_confidence(tmp_path):
    path = _save_artifact(tmp_path, _artifact("Academic", "RED"))
    result = predict(_email(), path=path)

    assert result.category == "Academic"
    assert result.priority == "RED"
    assert result.confidence == result.category_confidence == result.priority_confidence == 0.94
    assert result.agrees_with_rules is True
    assert result.needs_review is False
    assert result.rule_category == "Academic"
    assert result.rule_priority == "RED"
    assert result.detected_deadline == "2026-03-03"
    assert result.suggested_action.startswith("Review now")
    assert result.classifier_version == ML_MODEL_VERSION
    assert result.classified_at.endswith("Z")


def test_predict_flags_disagreement_for_manual_review(tmp_path):
    path = _save_artifact(tmp_path, _artifact("Personal", "GREEN"))
    result = predict(_email(), path=path)

    assert result.agrees_with_rules is False
    assert result.needs_review is True
    assert "differs from the rules result" in result.explanation


def test_predict_clears_priority_for_bulk_categories(tmp_path):
    path = _save_artifact(tmp_path, _artifact("Promotions", "GREEN"))
    result = predict(_email(), path=path)

    assert result.category == "Promotions"
    assert result.priority is None
    assert result.suggested_action == "No action required; review only if you are interested."


def test_predict_marks_low_confidence_for_review(tmp_path):
    path = _save_artifact(tmp_path, _artifact("Academic", "RED", review_threshold=0.99))
    assert predict(_email(), path=path).needs_review is True


def test_load_model_rejects_missing_and_incompatible_artifacts(tmp_path):
    missing = str(tmp_path / "missing.joblib")
    with pytest.raises(ModelNotFoundError, match="ML model not found"):
        load_model(missing)

    incomplete = _save_artifact(tmp_path, {"version": ML_MODEL_VERSION}, "incomplete.joblib")
    with pytest.raises(ModelLoadError, match="missing keys"):
        load_model(incomplete)

    wrong_version = _save_artifact(tmp_path, _artifact(version="ml-0.0.0"), "old.joblib")
    with pytest.raises(ModelLoadError, match="version is incompatible"):
        load_model(wrong_version)

    wrong_features = _save_artifact(tmp_path, _artifact(feature_version="ml-features-0.0.0"), "features.joblib")
    with pytest.raises(ModelLoadError, match="feature version is incompatible"):
        load_model(wrong_features)


def test_synthetic_examples_cover_all_categories():
    examples = build_synthetic_examples(variants_per_class=4, seed=7)
    assert len(examples) == len(CATEGORIES) * 4
    assert {example.category for example in examples} == set(CATEGORIES)
    assert all(example.priority is None or example.priority in PRIORITY_LABELS for example in examples)


def test_fixture_examples_have_expected_labels():
    examples = load_fixture_examples()
    assert len(examples) > 0
    assert all(example.category in CATEGORIES for example in examples)
    assert all(example.priority is None or example.priority in PRIORITY_LABELS for example in examples)


def test_training_produces_usable_artifact_and_metrics():
    examples = build_synthetic_examples(variants_per_class=12, seed=11)
    artifact, metrics = train(examples, seed=11, review_threshold=0.42)

    assert artifact["review_threshold"] == 0.42
    assert artifact["categories"] == list(CATEGORIES)
    assert metrics["train_size"] + metrics["test_size"] == len(examples)
    assert metrics["category_accuracy"] > 0.8
    evaluation = evaluate_examples(artifact, examples)
    assert evaluation["count"] == len(examples)
    assert evaluation["category_accuracy"] > 0.9


def test_ml_review_threshold_is_validated():
    settings = Settings(_env_file=None, ML_REVIEW_THRESHOLD="0.75")
    assert settings.ml_review_threshold == 0.75

    with pytest.raises(ValidationError, match="ML_REVIEW_THRESHOLD"):
        Settings(_env_file=None, ML_REVIEW_THRESHOLD="1.5")
    with pytest.raises(ValidationError, match="ML_REVIEW_THRESHOLD"):
        Settings(_env_file=None, ML_REVIEW_THRESHOLD="-0.1")


def test_zero_review_threshold_is_preserved_by_training():
    examples = build_synthetic_examples(variants_per_class=12, seed=11)
    artifact, _ = train(examples, seed=11, review_threshold=0.0)
    assert artifact["review_threshold"] == 0.0
