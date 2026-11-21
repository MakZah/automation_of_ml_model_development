import json
from pathlib import Path
import joblib
import matplotlib

import matplotlib.pyplot as plt
import mlflow
import mlflow.sklearn
import pandas as pd
from sklearn.metrics import RocCurveDisplay, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import GridSearchCV
from src.data.validation import TARGET
from src.models.pipeline import create_pipeline

matplotlib.use("Agg")


def calculate_metrics(y, prediction, probability):
    return {
        "roc_auc": float(roc_auc_score(y, probability)),
        "precision": float(precision_score(y, prediction, zero_division=0)),
        "recall": float(recall_score(y, prediction, zero_division=0)),
        "f1": float(f1_score(y, prediction, zero_division=0)),
    }


def main():
    train = pd.read_csv("data/processed/train.csv")
    test = pd.read_csv("data/processed/test.csv")
    X_train, y_train = train.drop(columns=TARGET), train[TARGET]
    X_test, y_test = test.drop(columns=TARGET), test[TARGET]
    # Пять кандидатов оцениваются на train с помощью stratified 3-fold CV.
    search = GridSearchCV(
        create_pipeline(),
        {"classifier__C": [0.01, 0.1, 1.0, 10.0, 100.0]},
        scoring="roc_auc",
        cv=3,
        n_jobs=1,
        refit=True,
    )
    search.fit(X_train, y_train)
    mlflow.set_tracking_uri(Path("mlruns").resolve().as_uri())
    mlflow.set_experiment("Credit_Default_Prediction")
    for index, params in enumerate(search.cv_results_["params"]):
        with mlflow.start_run(run_name=f"candidate_{index + 1}"):
            mlflow.log_params(params)
            mlflow.log_metric("cv_roc_auc", float(search.cv_results_["mean_test_score"][index]))
            mlflow.log_param("selected", index == search.best_index_)
    model = search.best_estimator_
    metrics = calculate_metrics(y_test, model.predict(X_test), model.predict_proba(X_test)[:, 1])
    Path("models").mkdir(exist_ok=True)
    Path("reports").mkdir(exist_ok=True)
    joblib.dump(model, "models/credit_default_model.pkl")
    Path("metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    RocCurveDisplay.from_estimator(model, X_test, y_test)
    plt.savefig("reports/roc_curve.png", bbox_inches="tight")
    plt.close()
    with mlflow.start_run(run_name="best_model"):
        mlflow.log_params(search.best_params_)
        mlflow.log_metric("cv_roc_auc", float(search.best_score_))
        mlflow.log_metrics(metrics)
        mlflow.log_artifact("reports/roc_curve.png")
        mlflow.log_artifact("metrics.json")
        mlflow.sklearn.log_model(model, "model")
    print(json.dumps({"best_params": search.best_params_, "metrics": metrics}, indent=2))


if __name__ == "__main__":
    main()
