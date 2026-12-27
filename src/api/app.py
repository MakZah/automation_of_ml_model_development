import os
import hashlib
import time
from functools import lru_cache
import joblib
import pandas as pd
import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from pydantic import BaseModel, Field

app = FastAPI(title="Credit Default Prediction API")
REQUESTS = Counter("credit_api_requests_total", "HTTP requests", ["method", "path", "status"])
LATENCY = Histogram("credit_api_request_seconds", "Request duration", ["method", "path"])


@app.middleware("http")
async def observe(request: Request, call_next):
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        path = request.scope.get("route")
        route = path.path if path else "unmatched"
        REQUESTS.labels(request.method, route, str(status)).inc()
        LATENCY.labels(request.method, route).observe(time.perf_counter() - start)


@app.get("/metrics", include_in_schema=False)
def metrics_endpoint():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/health/ready")
def readiness():
    try:
        load_model()
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="Model unavailable") from exc
    return {"status": "ready"}


class ClientData(BaseModel):
    LIMIT_BAL: float = Field(ge=0)
    SEX: int = Field(ge=1, le=2)
    EDUCATION: int
    MARRIAGE: int
    AGE: int = Field(ge=18, le=100)
    PAY_0: int
    PAY_2: int
    PAY_3: int
    PAY_4: int
    PAY_5: int
    PAY_6: int
    BILL_AMT1: float
    BILL_AMT2: float
    BILL_AMT3: float
    BILL_AMT4: float
    BILL_AMT5: float
    BILL_AMT6: float
    PAY_AMT1: float
    PAY_AMT2: float
    PAY_AMT3: float
    PAY_AMT4: float
    PAY_AMT5: float
    PAY_AMT6: float


class OnnxCreditModel:
    """Use the trained sklearn preprocessing and an ONNX neural classifier."""

    def __init__(self, pipeline_path, onnx_path):
        import onnxruntime as ort

        self.preprocessor = joblib.load(pipeline_path)[:-1]
        self.session = ort.InferenceSession(onnx_path, providers=["CPUExecutionProvider"])

    def predict_proba(self, frame):
        values = self.preprocessor.transform(frame)
        if hasattr(values, "toarray"):
            values = values.toarray()
        values = np.asarray(values, dtype=np.float32)
        return self.session.run(None, {self.session.get_inputs()[0].name: values})[1]

    def predict(self, frame):
        return (self.predict_proba(frame)[:, 1] >= 0.5).astype(int)


@lru_cache(maxsize=1)
def load_model():
    engine = os.getenv("MODEL_ENGINE", "sklearn")
    if engine == "onnx":
        return OnnxCreditModel(
            os.getenv("NEURAL_PIPELINE_PATH", "models/neural/neural_pipeline.pkl"),
            os.getenv("ONNX_MODEL_PATH", "models/neural/neural.onnx"),
        )
    if engine != "sklearn":
        raise ValueError(f"Unsupported model engine: {engine}")
    return joblib.load(os.getenv("MODEL_PATH", "models/credit_default_model.pkl"))


@app.get("/")
def root():
    return {"message": "Credit Default Prediction API"}


@lru_cache(maxsize=1)
def load_candidate():
    return joblib.load(os.environ["CANDIDATE_MODEL_PATH"])


def choose_variant(client_id):
    """Stable assignment; candidate remains off until explicitly configured."""
    candidate = os.getenv("CANDIDATE_MODEL_PATH")
    fraction = float(os.getenv("AB_CANDIDATE_FRACTION", "0"))
    if not 0 <= fraction <= 1:
        raise ValueError("AB_CANDIDATE_FRACTION must be between 0 and 1")
    if not candidate or not client_id or fraction == 0:
        return "baseline"
    bucket = int(hashlib.sha256(client_id.encode("utf-8")).hexdigest()[:8], 16) / 2**32
    return "candidate" if bucket < fraction else "baseline"


@app.post("/predict")
def predict(data: ClientData, request: Request):
    try:
        variant = choose_variant(request.headers.get("X-Client-Id"))
        model = load_candidate() if variant == "candidate" else load_model()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail="Model not found; run dvc repro first") from exc
    frame = pd.DataFrame([data.model_dump()])
    return {
        "default_prediction": int(model.predict(frame)[0]),
        "default_probability": float(model.predict_proba(frame)[0, 1]),
        "model_variant": variant,
    }
