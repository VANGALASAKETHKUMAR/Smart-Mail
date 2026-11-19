"""Cross-language parity: the Python port must match the TypeScript engine.

The golden file (packages/shared/fixtures/classification-golden.json) is
generated from apps/web/src/lib/rules.ts by
apps/web/scripts/emit-classification-golden.mts. Compare every shared output
field field-for-field; regenerate the golden whenever the TypeScript rules
change, otherwise this test fails.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.services.classification import RuleInput, classify_email

_FIXTURES = Path(__file__).resolve().parents[2] / "packages" / "shared" / "fixtures"

PARITY_FIELDS = (
    ("priority", "priority"),
    ("category", "category"),
    ("confidence", "confidence"),
    ("explanation", "explanation"),
    ("suggestedAction", "suggested_action"),
    ("detectedDeadline", "detected_deadline"),
    ("needsReview", "needs_review"),
    ("classifierVersion", "classifier_version"),
)


@pytest.fixture(scope="module")
def cases() -> dict:
    return json.loads((_FIXTURES / "classification-cases.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def golden() -> dict:
    return json.loads((_FIXTURES / "classification-golden.json").read_text(encoding="utf-8"))


def _classify(case: dict) -> dict:
    result = classify_email(
        RuleInput(
            from_name=case["from"]["name"],
            from_address=case["from"]["address"],
            subject=case["subject"],
            snippet=case.get("snippet", ""),
            body=case["body"],
            received_at=case["receivedAt"],
            has_attachments=case.get("hasAttachments", False),
        ),
        case["receivedAt"],
    )
    return {
        ts: getattr(result, py)
        for ts, py in PARITY_FIELDS
    }


def test_golden_covers_same_cases_as_fixture(cases: dict, golden: dict) -> None:
    case_ids = [c["id"] for c in cases["cases"]]
    golden_ids = [r["id"] for r in golden["results"]]
    assert sorted(case_ids) == sorted(golden_ids)


def test_every_case_matches_the_golden(cases: dict, golden: dict) -> None:
    expected_by_id = {r["id"]: r for r in golden["results"]}
    for case in cases["cases"]:
        expected = expected_by_id[case["id"]]
        expected_fields = {k: v for k, v in expected.items() if k != "id"}
        actual = _classify(case)
        assert actual == expected_fields, (
            f"case {case['id']} diverged from the TypeScript golden.\n"
            f"expected={expected_fields}\nactual={actual}\n"
            "If apps/web/src/lib/rules.ts changed, re-run "
            "`npx vite-node scripts/emit-classification-golden.mts`."
        )


def test_classifier_version_is_locked(cases: dict, golden: dict) -> None:
    assert cases["cases"], "fixture must not be empty"
    first = _classify(cases["cases"][0])
    assert first["classifierVersion"] == golden["classifierVersion"] == "rules-1.0.0"


def test_demo_dataset_matches_engine_computed_labels() -> None:
    """The canonical demo dataset (single source of truth for web + backend
    demos) must classify exactly to its recorded `expected` labels, after the
    shared loader materialises offsets/tokens the same way as the TS loader."""
    from app.services.demo_data import SEEDS, _FIXTURE_PATH  # type: ignore[attr-defined]

    fixture = json.loads(_FIXTURE_PATH.read_text(encoding="utf-8"))
    expected_by_id = {
        email["id"]: email["expected"] for email in fixture["emails"]
    }
    assert len(fixture["emails"]) >= 50
    assert len(SEEDS) == len(fixture["emails"])

    mismatches: list[str] = []
    for seed in SEEDS:
        expected = expected_by_id[seed.id]
        if (seed.category, seed.priority) != (expected["category"], expected["priority"]):
            mismatches.append(
                f"{seed.id}: engine={seed.category}/{seed.priority}, "
                f"expected={expected['category']}/{expected['priority']}"
            )
    assert mismatches == [], "\n".join(mismatches)