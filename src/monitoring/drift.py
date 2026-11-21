import argparse
import numpy as np
import pandas as pd
import requests


def psi(reference, current, bins=10):
    reference, current = np.asarray(reference), np.asarray(current)
    edges = np.unique(np.quantile(reference, np.linspace(0, 1, bins + 1)))
    if len(edges) < 2:
        return 0.0 if np.all(current == reference[0]) else float("inf")
    edges[0], edges[-1] = -np.inf, np.inf
    a = np.histogram(reference, bins=edges)[0] / len(reference)
    b = np.histogram(current, bins=edges)[0] / len(current)
    a, b = np.maximum(a, 1e-6), np.maximum(b, 1e-6)
    return float(np.sum((b - a) * np.log(b / a)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000/predict")
    parser.add_argument("--sample-size", type=int, default=100)
    args = parser.parse_args()
    train = pd.read_csv("data/processed/train.csv")
    test = pd.read_csv("data/processed/test.csv").head(args.sample_size)
    print(f"PSI LIMIT_BAL: {psi(train.LIMIT_BAL, test.LIMIT_BAL):.4f}")
    for row in test.drop(columns="default.payment.next.month").to_dict(orient="records"):
        response = requests.post(args.url, json=row, timeout=10)
        response.raise_for_status()
    print(f"Sent {len(test)} records to API")


if __name__ == "__main__":
    main()
