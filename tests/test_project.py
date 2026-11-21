import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from pandera.errors import SchemaErrors
from sklearn.dummy import DummyClassifier
from src.api.app import app, load_model
from src.data.gx_validation import validate_with_gx
from src.data.validation import TARGET, validate_data
from src.features.build_features import CreditFeatures
from src.models.pipeline import create_pipeline
from src.models.train import calculate_metrics
from src.monitoring.drift import psi


@pytest.fixture
def data():
    return pd.read_csv("tests/fixtures/credit_sample.csv")


def test_validation_rejects_anomalies(data):
    validate_data(data)
    data.loc[0, "AGE"] = 150
    with pytest.raises(SchemaErrors):
        validate_data(data)


def test_features(data):
    transformed = CreditFeatures().fit_transform(data)
    assert transformed.loc[0, "mean_bill"] == pytest.approx(
        data.loc[0, [f"BILL_AMT{i}" for i in range(1, 7)]].mean()
    )
    assert "mean_bill" not in data


def test_metrics():
    metrics = calculate_metrics([0, 0, 1, 1], [0, 1, 1, 1], [0.1, 0.6, 0.8, 0.9])
    assert metrics == pytest.approx({"roc_auc": 1.0, "precision": 2 / 3, "recall": 1, "f1": 0.8})


def test_psi():
    assert psi(np.arange(100), np.arange(100)) == pytest.approx(0)
    assert psi(np.arange(100), np.arange(100) + 50) > 0


def test_api_prediction(data, monkeypatch):
    X, y = data.drop(columns=TARGET), data[TARGET]
    model = create_pipeline().set_params(classifier=DummyClassifier(strategy="prior"))
    model.fit(X, y)
    monkeypatch.setattr("src.api.app.load_model", lambda: model)
    payload = X.iloc[0].drop(labels="ID").to_dict()
    response = TestClient(app).post("/predict", json=payload)
    assert response.status_code == 200
    assert 0 <= response.json()["default_probability"] <= 1
    assert TestClient(app).post("/predict", json={}).status_code == 422
    load_model.cache_clear()


def test_great_expectations_rejects_invalid_data(data):
    assert validate_with_gx(data).success
    data.loc[0, "AGE"] = 150
    assert not validate_with_gx(data).success
