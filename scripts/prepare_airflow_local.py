"""Create an isolated Airflow demo workspace using synthetic incoming rows."""

from pathlib import Path
import shutil

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DESTINATION = ROOT / "local" / "airflow" / "project"


def main():
    if DESTINATION.exists():
        raise SystemExit(f"Demo workspace already exists; preserve it: {DESTINATION}")
    train = ROOT / "data/processed/train.csv"
    test = ROOT / "data/processed/test.csv"
    model = ROOT / "models/neural/neural_pipeline.pkl"
    for path in (train, test, model):
        if not path.is_file():
            raise SystemExit(f"Missing {path}; run dvc repro first")
    DESTINATION.mkdir(parents=True)
    shutil.copytree(ROOT / "src", DESTINATION / "src", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(
        ROOT / "airflow/dags",
        DESTINATION / "airflow/dags",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    for source in (train, test, model):
        dest = DESTINATION / source.relative_to(ROOT)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)
    incoming = pd.read_csv(train).head(200).copy()
    incoming["LIMIT_BAL"] += 1
    incoming_path = DESTINATION / "data/incoming/current.csv"
    incoming_path.parent.mkdir(parents=True, exist_ok=True)
    incoming.to_csv(incoming_path, index=False)
    print(f"Created isolated demo workspace: {DESTINATION}")
    print("Incoming data are synthetic, derived from training rows; not production data.")


if __name__ == "__main__":
    main()
