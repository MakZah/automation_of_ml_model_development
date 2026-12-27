"""Benchmark an ONNX classifier with installed CPU and optional GPU providers."""

import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np
import onnxruntime as ort


def measure(session, inputs, repeats):
    session.run(None, inputs)
    durations = []
    for _ in range(repeats):
        start = perf_counter()
        session.run(None, inputs)
        durations.append((perf_counter() - start) * 1000)
    return {"median_ms": float(np.median(durations)), "p95_ms": float(np.percentile(durations, 95))}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="models/neural/neural.onnx")
    parser.add_argument("--batch", default="reports/neural_batch.npy")
    parser.add_argument("--provider", default="DmlExecutionProvider")
    parser.add_argument("--output", default="reports/provider_benchmark.json")
    parser.add_argument("--repeats", type=int, default=30)
    args = parser.parse_args()
    if args.provider not in ort.get_available_providers():
        raise SystemExit(
            f"Unavailable provider: {args.provider}; available: {ort.get_available_providers()}"
        )
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    batch = np.load(args.batch).astype(np.float32)
    options = ort.SessionOptions()
    options.enable_mem_pattern = False
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    options.enable_profiling = True
    options.profile_file_prefix = str(output.parent / "provider_profile")
    accelerated = ort.InferenceSession(
        args.model, sess_options=options, providers=[args.provider, "CPUExecutionProvider"]
    )
    cpu = ort.InferenceSession(args.model, providers=["CPUExecutionProvider"])
    cpu_inputs = {cpu.get_inputs()[0].name: batch}
    accelerated_inputs = {accelerated.get_inputs()[0].name: batch}
    cpu_output = cpu.run(None, cpu_inputs)[1]
    accelerated_output = accelerated.run(None, accelerated_inputs)[1]
    result = {
        "runtime_version": ort.__version__,
        "requested_provider": args.provider,
        "session_providers": accelerated.get_providers(),
        "batch_size": len(batch),
        "repeats": args.repeats,
        "cpu": measure(cpu, cpu_inputs, args.repeats),
        "accelerated": measure(accelerated, accelerated_inputs, args.repeats),
        "max_abs_difference": float(np.max(np.abs(cpu_output - accelerated_output))),
    }
    profile_path = Path(accelerated.end_profiling())
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    providers = sorted(
        {
            entry.get("args", {}).get("provider")
            for entry in profile
            if entry.get("args", {}).get("provider")
        }
    )
    result["observed_node_providers"] = providers
    if args.provider not in providers:
        raise RuntimeError(f"No graph nodes executed on {args.provider}: {providers}")
    output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
