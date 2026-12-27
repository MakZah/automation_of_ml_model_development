"""Smoke-test isolated staging and production namespaces on a local Kubernetes cluster."""

import argparse
import csv
import json
from pathlib import Path
import socket
import subprocess
import time
import urllib.error
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[1]
MANIFESTS = [
    ROOT / "deployment/kubernetes/config.yaml",
    ROOT / "deployment/kubernetes/backend.yaml",
    ROOT / "deployment/kubernetes/frontend.yaml",
]
ALLOWED_CONTEXTS = {"docker-desktop", "kind-credit-ci"}


def run(context, *args, check=True):
    return subprocess.run(["kubectl", "--context", context, *args], check=check)


def example_payload():
    with (ROOT / "tests/fixtures/credit_sample.csv").open(encoding="utf-8", newline="") as handle:
        row = next(csv.DictReader(handle))
    row.pop("ID", None)
    row.pop("default.payment.next.month", None)
    return json.dumps({key: float(value) for key, value in row.items()}).encode("utf-8")


def smoke_api(context, namespace):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    process = subprocess.Popen(
        [
            "kubectl",
            "--context",
            context,
            "-n",
            namespace,
            "port-forward",
            "service/credit-scoring-api",
            f"{port}:8000",
            "--address",
            "127.0.0.1",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        base_url = f"http://127.0.0.1:{port}"
        deadline = time.monotonic() + 60
        while True:
            if process.poll() is not None:
                raise RuntimeError("kubectl port-forward exited unexpectedly")
            try:
                with urllib.request.urlopen(f"{base_url}/health/ready", timeout=3) as response:
                    if response.status == 200:
                        break
            except (OSError, urllib.error.URLError):
                pass
            if time.monotonic() > deadline:
                raise TimeoutError("API did not become ready")
            time.sleep(1)
        request = urllib.request.Request(
            f"{base_url}/predict",
            data=example_payload(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.load(response)
        if result.get("default_prediction") not in (0, 1):
            raise ValueError(f"Invalid prediction in {namespace}")
        probability = result.get("default_probability")
        if not isinstance(probability, (int, float)) or not 0 <= probability <= 1:
            raise ValueError(f"Invalid probability in {namespace}")
        print(f"{namespace}: readiness and prediction OK", flush=True)
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context", required=True, choices=sorted(ALLOWED_CONTEXTS))
    args = parser.parse_args()
    suffix = uuid.uuid4().hex[:8]
    created = []
    try:
        for environment in ("staging", "production"):
            namespace = f"credit-demo-{environment}-{suffix}"
            run(args.context, "create", "namespace", namespace)
            created.append(namespace)
            for manifest in MANIFESTS:
                run(args.context, "-n", namespace, "apply", "-f", str(manifest))
            # The demo uses one replica per component to fit a small local cluster.
            # HPA has a minimum of two, so remove only the temporary namespace's HPA.
            run(args.context, "-n", namespace, "delete", "hpa", "credit-scoring-api")
            for deployment in ("credit-scoring-api", "credit-scoring-frontend"):
                run(
                    args.context,
                    "-n",
                    namespace,
                    "scale",
                    f"deployment/{deployment}",
                    "--replicas=1",
                )
                run(
                    args.context,
                    "-n",
                    namespace,
                    "rollout",
                    "status",
                    f"deployment/{deployment}",
                    "--timeout=240s",
                )
            smoke_api(args.context, namespace)
    finally:
        for namespace in reversed(created):
            run(args.context, "delete", "namespace", namespace, "--wait=false", check=False)


if __name__ == "__main__":
    main()
