import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.dummy import DummyClassifier

from src.api.app import OnnxCreditModel, app, choose_variant
from src.data.validation import TARGET
from src.models.neural_export import export_neural
from src.models.pipeline import create_pipeline
from src.monitoring.concept_drift import conditional_rate_shift


def test_ab_assignment_and_default(monkeypatch):
    monkeypatch.delenv("CANDIDATE_MODEL_PATH", raising=False)
    assert choose_variant("client-1") == "baseline"
    monkeypatch.setenv("CANDIDATE_MODEL_PATH", "model.pkl")
    monkeypatch.setenv("AB_CANDIDATE_FRACTION", "1")
    assert choose_variant("client-1") == "candidate"
    assert choose_variant(None) == "baseline"
    monkeypatch.setenv("AB_CANDIDATE_FRACTION", "0.5")
    assert choose_variant("client-1") == choose_variant("client-1")
    monkeypatch.setenv("AB_CANDIDATE_FRACTION", "2")
    with pytest.raises(ValueError):
        choose_variant("client-1")


def test_metrics_and_readiness(monkeypatch):
    data = pd.read_csv("tests/fixtures/credit_sample.csv")
    model = create_pipeline().set_params(classifier=DummyClassifier(strategy="prior"))
    model.fit(data.drop(columns=TARGET), data[TARGET])
    monkeypatch.setattr("src.api.app.load_model", lambda: model)
    client = TestClient(app)
    assert client.get("/health/ready").status_code == 200
    assert "credit_api_requests_total" in client.get("/metrics").text


def test_onnx_conversion_and_quantization(tmp_path):
    data = pd.read_csv("tests/fixtures/credit_sample.csv").drop(columns="ID")
    data = pd.concat([data] * 8, ignore_index=True)
    metrics = export_neural(data, data, tmp_path, repeats=2)
    assert metrics["max_abs_difference"] < 1e-5
    assert np.isfinite(metrics["quantized_max_abs_difference"])
    assert (tmp_path / "neural.onnx").is_file()
    assert (tmp_path / "neural_int8.onnx").is_file()
    model = OnnxCreditModel(str(tmp_path / "neural_pipeline.pkl"), str(tmp_path / "neural.onnx"))
    predictions = model.predict_proba(data.drop(columns=TARGET).head(3))
    assert predictions.shape == (3, 2)
    assert np.allclose(predictions.sum(axis=1), 1.0, atol=1e-5)


def test_detects_conditional_target_shift():
    reference = pd.DataFrame({"AGE": np.arange(100), TARGET: [0, 1] * 50})
    current = pd.DataFrame({"AGE": np.arange(100), TARGET: [1] * 100})
    result = conditional_rate_shift(reference, current, "AGE", bins=2, min_count=10)
    assert result["status"] == "ok"
    assert max(item["absolute_change"] for item in result["bins"]) > 0.4
