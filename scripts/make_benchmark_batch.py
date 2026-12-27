"""Save an example preprocessed batch for provider benchmarks."""

from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from src.data.validation import TARGET


def main():
    model = joblib.load("models/neural/neural_pipeline.pkl")
    data = pd.read_csv("data/processed/test.csv").drop(columns=TARGET).head(256)
    batch = model[:-1].transform(data)
    if hasattr(batch, "toarray"):
        batch = batch.toarray()
    Path("reports").mkdir(exist_ok=True)
    np.save("reports/neural_batch.npy", np.asarray(batch, dtype=np.float32))


if __name__ == "__main__":
    main()
