"""Weekly drift check, conditional retraining and quality gate; no automatic promotion."""

from datetime import datetime, timedelta
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

from airflow import DAG
from airflow.operators.python import BranchPythonOperator, PythonOperator
from airflow.operators.empty import EmptyOperator

PROJECT_ROOT = Path(os.environ.get("CREDIT_PROJECT_ROOT", "/opt/credit-scoring"))
CURRENT = Path(
    os.environ.get("CREDIT_CURRENT_DATA", str(PROJECT_ROOT / "data/incoming/current.csv"))
)


def check_drift(**context):
    import pandas as pd
    from src.monitoring.evidently_report import create_report

    if not CURRENT.exists():
        raise FileNotFoundError(f"Incoming data missing: {CURRENT}")
    reference = pd.read_csv(PROJECT_ROOT / "data/processed/train.csv")
    current = pd.read_csv(CURRENT)
    report = create_report(reference, current, PROJECT_ROOT / "reports/airflow_drift.html")
    drift = report["metrics"][0]["result"]["dataset_drift"]
    digest = hashlib.sha256(CURRENT.read_bytes()).hexdigest()
    marker = PROJECT_ROOT / "models/last_candidate_data.sha256"
    is_new = not marker.exists() or marker.read_text(encoding="utf-8") != digest
    forced = bool((context["dag_run"].conf or {}).get("force", False))
    context["ti"].xcom_push(key="data_hash", value=digest)
    print(f"Incoming batch: new={is_new}, data_drift={drift}, forced={forced}")
    if is_new or forced:
        return "retrain"
    return "skip_retrain"


def retrain(**context):
    import pandas as pd
    from src.data.validation import TARGET, validate_data

    incoming = validate_data(pd.read_csv(CURRENT))
    train = pd.read_csv(PROJECT_ROOT / "data/processed/train.csv")
    test = pd.read_csv(PROJECT_ROOT / "data/processed/test.csv")
    # Reject overlap with holdout before using newly labelled records for training.
    common = [c for c in test.columns if c in incoming.columns and c != TARGET]
    test_hash = set(pd.util.hash_pandas_object(test[common], index=False))
    incoming_hash = pd.util.hash_pandas_object(incoming[common], index=False)
    if incoming_hash.isin(test_hash).any():
        raise ValueError("Incoming data overlaps the holdout; supply independent labelled data")
    combined = pd.concat([train, incoming[train.columns]], ignore_index=True).drop_duplicates()
    run_id = context["ts_nodash"].replace(":", "_")
    destination = PROJECT_ROOT / "models/candidates" / run_id
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        (work / "data/processed").mkdir(parents=True)
        combined.to_csv(work / "data/processed/train.csv", index=False)
        test.to_csv(work / "data/processed/test.csv", index=False)
        env = os.environ.copy()
        env["PYTHONPATH"] = str(PROJECT_ROOT) + os.pathsep + env.get("PYTHONPATH", "")
        subprocess.run(
            [sys.executable, "-m", "src.models.neural_export", "--repeats", "3"],
            cwd=work,
            env=env,
            check=True,
        )
        shutil.copytree(work / "models/neural", destination, dirs_exist_ok=True)
    context["ti"].xcom_push(key="candidate_dir", value=str(destination))
    print(f"Candidate written to {destination}; target column: {TARGET}")


def validate_candidate(**context):
    ti = context["ti"]
    candidate = Path(ti.xcom_pull(task_ids="retrain", key="candidate_dir"))
    metrics = json.loads((candidate / "benchmark.json").read_text(encoding="utf-8"))
    import joblib
    import pandas as pd
    from sklearn.metrics import roc_auc_score
    from src.data.validation import TARGET

    holdout = pd.read_csv(PROJECT_ROOT / "data/processed/test.csv")
    baseline = joblib.load(PROJECT_ROOT / "models/neural/neural_pipeline.pkl")
    baseline_auc = roc_auc_score(
        holdout[TARGET], baseline.predict_proba(holdout.drop(columns=TARGET))[:, 1]
    )
    candidate_auc = metrics["onnx"]["roc_auc"]
    if candidate_auc < baseline_auc - 0.02:
        raise ValueError(f"Candidate ROC-AUC below quality gate: {candidate_auc}")
    (PROJECT_ROOT / "models/last_candidate_data.sha256").write_text(
        ti.xcom_pull(task_ids="check_drift", key="data_hash"), encoding="utf-8"
    )
    print("Candidate passed. Promote through a separate reviewed release.")


with DAG(
    dag_id="credit_scoring_retraining",
    start_date=datetime(2024, 1, 1),
    schedule_interval="@weekly",
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=5)},
    tags=["credit-scoring", "mlops"],
) as dag:
    drift = BranchPythonOperator(task_id="check_drift", python_callable=check_drift)
    train = PythonOperator(task_id="retrain", python_callable=retrain)
    gate = PythonOperator(task_id="validate_candidate", python_callable=validate_candidate)
    skip = EmptyOperator(task_id="skip_retrain")
    drift >> [train, skip]
    train >> gate
