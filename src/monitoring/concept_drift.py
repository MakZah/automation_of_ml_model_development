"""Compare conditional default rates and model performance on labelled data."""

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, recall_score, roc_auc_score

from src.data.validation import TARGET


def conditional_rate_shift(reference, current, feature, bins=5, min_count=50):
    edges = np.unique(np.quantile(reference[feature], np.linspace(0, 1, bins + 1)))
    if len(edges) < 2:
        return {"status": "insufficient_variation", "bins": []}
    edges[0], edges[-1] = -np.inf, np.inf
    reference_bins = pd.cut(reference[feature], edges, include_lowest=True, labels=False)
    current_bins = pd.cut(current[feature], edges, include_lowest=True, labels=False)
    comparisons = []
    for bucket in range(len(edges) - 1):
        ref_y = reference.loc[reference_bins == bucket, TARGET]
        cur_y = current.loc[current_bins == bucket, TARGET]
        if len(ref_y) >= min_count and len(cur_y) >= min_count:
            comparisons.append(
                {
                    "bin": bucket,
                    "reference_count": len(ref_y),
                    "current_count": len(cur_y),
                    "reference_rate": float(ref_y.mean()),
                    "current_rate": float(cur_y.mean()),
                    "absolute_change": float(abs(ref_y.mean() - cur_y.mean())),
                }
            )
    return {"status": "ok" if comparisons else "insufficient_samples", "bins": comparisons}


def evaluate_model(model, data):
    y = data[TARGET]
    if y.nunique() != 2:
        raise ValueError("Both target classes are required for performance monitoring")
    features = data.drop(columns=TARGET)
    predicted = model.predict(features)
    probabilities = model.predict_proba(features)[:, 1]
    return {
        "roc_auc": float(roc_auc_score(y, probabilities)),
        "f1": float(f1_score(y, predicted, zero_division=0)),
        "recall": float(recall_score(y, predicted, zero_division=0)),
    }


def compare_labelled_data(reference, current, model, threshold=0.1, min_count=50):
    if TARGET not in reference or TARGET not in current:
        raise ValueError("True labels are required for concept and performance drift")
    shifts = {
        name: conditional_rate_shift(reference, current, name, min_count=min_count)
        for name in ("AGE", "LIMIT_BAL")
    }
    deltas = [bucket["absolute_change"] for value in shifts.values() for bucket in value["bins"]]
    ref_metrics, current_metrics = evaluate_model(model, reference), evaluate_model(model, current)
    return {
        "conditional_rate_shifts": shifts,
        "concept_shift_flag": max(deltas) > threshold if deltas else None,
        "threshold": threshold,
        "reference_performance": ref_metrics,
        "current_performance": current_metrics,
        "roc_auc_change": current_metrics["roc_auc"] - ref_metrics["roc_auc"],
        "interpretation": "Exploratory conditional rates, not proof of causal concept drift.",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference", default="data/processed/train.csv")
    parser.add_argument("--current", default="data/processed/test.csv")
    parser.add_argument("--model", default="models/credit_default_model.pkl")
    parser.add_argument("--output", default="reports/concept_drift.json")
    args = parser.parse_args()
    result = compare_labelled_data(
        pd.read_csv(args.reference), pd.read_csv(args.current), joblib.load(args.model)
    )
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"Labelled-data report: {path}")


if __name__ == "__main__":
    main()
