"""Train a neural network and export the classifier after fitted preprocessing."""

import argparse
import json
from pathlib import Path
from time import perf_counter

import joblib
import numpy as np
import onnx
import onnxruntime as ort
import pandas as pd
from onnxruntime.quantization import QuantType, quantize_dynamic
from sklearn.metrics import f1_score, roc_auc_score
from sklearn.neural_network import MLPClassifier
from skl2onnx import convert_sklearn
from skl2onnx.common.data_types import FloatTensorType

from src.data.validation import TARGET
from src.models.pipeline import create_pipeline


def timed(fn, repeats):
    fn()
    samples = []
    for _ in range(repeats):
        start = perf_counter()
        fn()
        samples.append((perf_counter() - start) * 1000)
    return {"median_ms": float(np.median(samples)), "p95_ms": float(np.percentile(samples, 95))}


def export_neural(train, test, output_dir, repeats=30):
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    model = create_pipeline().set_params(
        classifier=MLPClassifier(
            hidden_layer_sizes=(64, 32), max_iter=100, random_state=42, early_stopping=True
        )
    )
    model.fit(train.drop(columns=TARGET), train[TARGET])
    X_test, y_test = test.drop(columns=TARGET), test[TARGET]
    transformed = model[:-1].transform(X_test)
    if hasattr(transformed, "toarray"):
        transformed = transformed.toarray()
    batch = np.asarray(transformed, dtype=np.float32)
    classifier = model.named_steps["classifier"]
    joblib.dump(model, output / "neural_pipeline.pkl")
    onnx_model = convert_sklearn(
        classifier,
        initial_types=[("features", FloatTensorType([None, batch.shape[1]]))],
        options={id(classifier): {"zipmap": False}},
        target_opset=17,
    )
    onnx.checker.check_model(onnx_model)
    full_path = output / "neural.onnx"
    full_path.write_bytes(onnx_model.SerializeToString())
    quant_path = output / "neural_int8.onnx"
    quantize_dynamic(str(full_path), str(quant_path), weight_type=QuantType.QInt8)
    providers = ["CPUExecutionProvider"]
    full = ort.InferenceSession(str(full_path), providers=providers)
    quantized = ort.InferenceSession(str(quant_path), providers=providers)
    inputs = {full.get_inputs()[0].name: batch}
    q_inputs = {quantized.get_inputs()[0].name: batch}
    sklearn_probability = classifier.predict_proba(batch)[:, 1]
    full_probability = full.run(None, inputs)[1][:, 1]
    quant_probability = quantized.run(None, q_inputs)[1][:, 1]
    error = float(np.max(np.abs(sklearn_probability - full_probability)))
    if error > 1e-5:
        raise ValueError(f"ONNX conversion mismatch: {error}")
    sample = batch[:256]
    metrics = {
        "max_abs_difference": error,
        "rows": len(batch),
        "batch_size": len(sample),
        "note": "Classifier inference only, CPU; preprocessing and API overhead excluded.",
        "providers_available": ort.get_available_providers(),
    }
    for name, probabilities, size in [
        ("sklearn", sklearn_probability, (output / "neural_pipeline.pkl").stat().st_size),
        ("onnx", full_probability, full_path.stat().st_size),
        ("onnx_int8", quant_probability, quant_path.stat().st_size),
    ]:
        metrics[name] = {
            "roc_auc": float(roc_auc_score(y_test, probabilities)),
            "f1": float(f1_score(y_test, probabilities >= 0.5)),
            "bytes": size,
        }
    metrics["sklearn"].update(timed(lambda: classifier.predict_proba(sample), repeats))
    metrics["onnx"].update(
        timed(lambda: full.run(None, {full.get_inputs()[0].name: sample}), repeats)
    )
    metrics["onnx_int8"].update(
        timed(lambda: quantized.run(None, {quantized.get_inputs()[0].name: sample}), repeats)
    )
    metrics["quantized_max_abs_difference"] = float(
        np.max(np.abs(full_probability - quant_probability))
    )
    (output / "benchmark.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps(metrics, indent=2))
    return metrics


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", default="data/processed/train.csv")
    parser.add_argument("--test", default="data/processed/test.csv")
    parser.add_argument("--output", default="models/neural")
    parser.add_argument("--repeats", type=int, default=30)
    args = parser.parse_args()
    export_neural(pd.read_csv(args.train), pd.read_csv(args.test), args.output, args.repeats)


if __name__ == "__main__":
    main()
