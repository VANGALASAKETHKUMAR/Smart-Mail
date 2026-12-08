"""Train and save the advisory Smart-Mail classifier."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

import joblib
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.constants import CATEGORIES, PRIORITIES, is_bulk_category
from app.services.classification import RuleInput
from app.services.ml_classifier import resolve_model_path
from app.services.ml_data import TrainingExample, build_synthetic_examples, load_fixture_examples
from app.services.ml_training import evaluate_examples, train
from app.models.mail import ClassificationOverride, EmailMessage


def _iso_received(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat().replace("+00:00", "Z")


def load_manual_examples(database_url: str | None = None) -> list[TrainingExample]:
    engine = create_engine(database_url or settings.database_url)
    examples: list[TrainingExample] = []
    with Session(engine) as db:
        rows = db.execute(
            select(ClassificationOverride, EmailMessage).join(
                EmailMessage, ClassificationOverride.email_id == EmailMessage.id
            )
        ).all()
        for override, email in rows:
            if override.category not in CATEGORIES:
                continue
            priority = override.priority
            if is_bulk_category(override.category):
                priority = None
            elif priority not in PRIORITIES:
                continue
            recipients = tuple(
                (str(entry.get("name", "")), str(entry.get("address", "")))
                for entry in (email.to_json or [])
                if isinstance(entry, dict)
            )
            examples.append(
                TrainingExample(
                    input=RuleInput(
                        from_name=email.from_name,
                        from_address=email.from_address,
                        subject=email.subject,
                        snippet=email.snippet,
                        body="",
                        received_at=_iso_received(email.received_at),
                        to=recipients,
                        has_attachments=bool(email.has_attachments),
                    ),
                    category=override.category,
                    priority=priority,
                )
            )
    engine.dispose()
    return examples


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=settings.ml_model_path, help="Model output path")
    parser.add_argument("--variants-per-class", type=int, default=160)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--include-overrides", action="store_true", help="Include manual UI decisions as labels")
    parser.add_argument("--database-url", default=None, help="Override DATABASE_URL for reading manual labels")
    parser.add_argument("--no-fixture-report", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    examples = build_synthetic_examples(variants_per_class=args.variants_per_class, seed=args.seed)

    manual_count = 0
    if args.include_overrides:
        manual = load_manual_examples(args.database_url)
        manual_count = len(manual)
        examples.extend(manual)

    artifact, metrics = train(examples, seed=args.seed)
    output_path = resolve_model_path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(artifact, output_path)

    report = {"holdout": metrics}
    if not args.no_fixture_report:
        fixtures = load_fixture_examples()
        report["fixtures"] = evaluate_examples(artifact, fixtures)
    metrics_path = output_path.with_suffix(".metrics.json")
    metrics_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"Trained on {len(examples)} examples ({manual_count} manual labels)")
    print(f"Holdout category accuracy: {metrics['category_accuracy']:.3f}")
    print(f"Holdout priority accuracy: {metrics['priority_accuracy']:.3f}")
    if "fixtures" in report:
        fixture_report = report["fixtures"]
        print(
            "Fixture accuracy: "
            f"category {fixture_report['category_accuracy']:.3f}, "
            f"priority {fixture_report['priority_accuracy']:.3f} "
            f"across {fixture_report['count']} emails"
        )
    print(f"Saved model: {output_path}")
    print(f"Saved metrics: {metrics_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
