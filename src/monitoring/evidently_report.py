"""Data drift and, when labels are available, performance monitoring."""

import argparse
import json
from pathlib import Path
import pandas as pd
from evidently.metric_preset import DataDriftPreset, ClassificationPreset
from evidently.report import Report

from src.data.validation import TARGET


def create_report(reference, current, destination, performance=False):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    # The target is excluded from data drift, so labels cannot leak into drift signals.
    if performance:
        if TARGET not in reference or TARGET not in current:
            raise ValueError("Performance monitoring requires ground truth in both datasets")
        import joblib
        from evidently import ColumnMapping

        model = joblib.load("models/credit_default_model.pkl")
        for frame in (reference, current):
            frame["prediction"] = model.predict(frame.drop(columns=TARGET))
        report = Report(metrics=[ClassificationPreset()])
        report.run(
            reference_data=reference,
            current_data=current,
            column_mapping=ColumnMapping(target=TARGET, prediction="prediction"),
        )
    else:
        report = Report(metrics=[DataDriftPreset()])
        report.run(
            reference_data=reference.drop(columns=[TARGET], errors="ignore"),
            current_data=current.drop(columns=[TARGET], errors="ignore"),
        )
    report.save_html(str(destination))
    result = report.as_dict()
    destination.with_suffix(".json").write_text(
        json.dumps(result, indent=2, default=str), encoding="utf-8"
    )
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference", default="data/processed/train.csv")
    parser.add_argument("--current", default="data/processed/test.csv")
    parser.add_argument("--output", default="reports/drift.html")
    parser.add_argument("--performance", action="store_true")
    args = parser.parse_args()
    create_report(
        pd.read_csv(args.reference), pd.read_csv(args.current), args.output, args.performance
    )
    print(f"Report: {args.output}")


if __name__ == "__main__":
    main()
