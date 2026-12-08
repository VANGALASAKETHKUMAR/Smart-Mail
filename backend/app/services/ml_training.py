"""Training pipeline for the advisory mail classifier."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Sequence

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report
from sklearn.model_selection import train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline

from app.core.config import settings
from app.core.constants import CATEGORIES, is_bulk_category
from app.services.ml_classifier import FEATURE_VERSION, ML_MODEL_VERSION, PRIORITY_LABELS, build_feature_text
from app.services.ml_data import TrainingExample


def _features() -> FeatureUnion:
    return FeatureUnion(
        [
            (
                "word",
                TfidfVectorizer(
                    strip_accents="unicode",
                    ngram_range=(1, 2),
                    min_df=2,
                    max_features=60000,
                    sublinear_tf=True,
                ),
            ),
            (
                "char",
                TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(3, 5),
                    min_df=2,
                    max_features=120000,
                    sublinear_tf=True,
                ),
            ),
        ]
    )


def _classifier(seed: int) -> LogisticRegression:
    return LogisticRegression(
        max_iter=2000,
        class_weight="balanced",
        C=4.0,
        random_state=seed,
    )


def _combined_labels(examples: Sequence[TrainingExample]) -> list[str]:
    return [f"{example.category}|{example.priority or 'NONE'}" for example in examples]


def _stratify_for(examples: Sequence[TrainingExample]) -> list[str] | None:
    labels = _combined_labels(examples)
    counts = Counter(labels)
    if any(count < 2 for count in counts.values()):
        return None
    return labels


def train(
    examples: Sequence[TrainingExample],
    seed: int = 42,
    review_threshold: float | None = None,
) -> tuple[dict, dict]:
    if not examples:
        raise ValueError("No training examples provided")

    texts = [build_feature_text(example.input) for example in examples]
    category_labels = [example.category for example in examples]
    priority_labels = [example.priority or "NONE" for example in examples]

    train_x, test_x, train_cat, test_cat, train_pri, test_pri = train_test_split(
        texts,
        category_labels,
        priority_labels,
        test_size=0.2,
        random_state=seed,
        stratify=_stratify_for(examples),
    )

    category_model = Pipeline([("features", _features()), ("classifier", _classifier(seed))])
    priority_model = Pipeline([("features", _features()), ("classifier", _classifier(seed))])
    category_model.fit(train_x, train_cat)
    priority_model.fit(train_x, train_pri)

    predicted_cat = category_model.predict(test_x)
    predicted_pri = priority_model.predict(test_x)
    metrics = {
        "train_size": len(train_x),
        "test_size": len(test_x),
        "category_accuracy": round(accuracy_score(test_cat, predicted_cat), 4),
        "priority_accuracy": round(accuracy_score(test_pri, predicted_pri), 4),
        "category_report": classification_report(
            test_cat, predicted_cat, output_dict=True, zero_division=0
        ),
        "priority_report": classification_report(
            test_pri, predicted_pri, output_dict=True, zero_division=0
        ),
    }

    artifact = {
        "version": ML_MODEL_VERSION,
        "feature_version": FEATURE_VERSION,
        "trained_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "categories": list(CATEGORIES),
        "priorities": list(PRIORITY_LABELS),
        "review_threshold": review_threshold if review_threshold is not None else settings.ml_review_threshold,
        "category_model": category_model,
        "priority_model": priority_model,
        "metrics": metrics,
    }
    return artifact, metrics


def evaluate_examples(artifact: dict, examples: Sequence[TrainingExample]) -> dict:
    if not examples:
        return {"count": 0}
    texts = [build_feature_text(example.input) for example in examples]
    category_predictions = artifact["category_model"].predict(texts)
    priority_predictions = artifact["priority_model"].predict(texts)

    correct_category = 0
    correct_priority = 0
    for example, category, priority_label in zip(examples, category_predictions, priority_predictions):
        priority = None if priority_label == "NONE" else priority_label
        if is_bulk_category(category):
            priority = None
        correct_category += int(category == example.category)
        correct_priority += int(priority == example.priority)

    return {
        "count": len(examples),
        "category_accuracy": round(correct_category / len(examples), 4),
        "priority_accuracy": round(correct_priority / len(examples), 4),
    }
