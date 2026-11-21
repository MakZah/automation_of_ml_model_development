import os
from functools import lru_cache
import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="Credit Default Prediction API")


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


@lru_cache(maxsize=1)
def load_model():
    return joblib.load(os.getenv("MODEL_PATH", "models/credit_default_model.pkl"))


@app.get("/")
def root():
    return {"message": "Credit Default Prediction API"}


@app.post("/predict")
def predict(data: ClientData):
    try:
        model = load_model()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail="Model not found; run dvc repro first") from exc
    frame = pd.DataFrame([data.model_dump()])
    return {
        "default_prediction": int(model.predict(frame)[0]),
        "default_probability": float(model.predict_proba(frame)[0, 1]),
    }
