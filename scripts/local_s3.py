"""Start a persistent local S3-compatible store for an isolated Terraform demo."""

import json
import os
from pathlib import Path
import secrets
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "local" / "s3"
CREDENTIALS = DIRECTORY / "credentials.json"
CONTAINER = "credit-scoring-local-s3"
VOLUME = "credit-scoring-s3-data"
LABEL = "credit-scoring-terraform-state"
BUCKET = "credit-terraform-state"
IMAGE = (
    "ghcr.io/chrislusf/seaweedfs@"
    "sha256:f45e499e363ddc147b80f8f4e2afb8ed81792e89123d8417eb048f62206d1673"
)


def inspect(kind, name):
    result = subprocess.run(
        ["docker", kind, "inspect", name], capture_output=True, text=True, check=False
    )
    return json.loads(result.stdout)[0] if result.returncode == 0 else None


def main():
    try:
        import boto3
        from botocore.exceptions import ClientError, EndpointConnectionError
    except ImportError as exc:
        raise SystemExit("Install requirements-local-storage.txt first") from exc

    container = inspect("container", CONTAINER)
    volume = inspect("volume", VOLUME)
    if container and (container["Config"].get("Labels") or {}).get("app") != LABEL:
        raise SystemExit(f"An unrelated container named {CONTAINER} already exists")
    if (container or volume) and not CREDENTIALS.is_file():
        raise SystemExit("Existing storage found without its credentials; refusing to replace them")
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    if not CREDENTIALS.exists():
        values = {"access": secrets.token_hex(12), "secret": secrets.token_hex(24)}
        CREDENTIALS.write_text(json.dumps(values), encoding="utf-8")
        if os.name != "nt":
            CREDENTIALS.chmod(0o600)
    values = json.loads(CREDENTIALS.read_text(encoding="utf-8"))
    env = os.environ.copy()
    env.update(AWS_ACCESS_KEY_ID=values["access"], AWS_SECRET_ACCESS_KEY=values["secret"])
    if container:
        existing = dict(item.split("=", 1) for item in container["Config"]["Env"] if "=" in item)
        if any(
            existing.get(key) != env[key] for key in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY")
        ):
            raise SystemExit("Stored credentials do not match the existing S3 container")
        if not container["State"]["Running"]:
            subprocess.run(["docker", "start", CONTAINER], check=True, stdout=subprocess.DEVNULL)
    else:
        subprocess.run(
            [
                "docker",
                "run",
                "-d",
                "--name",
                CONTAINER,
                "--label",
                f"app={LABEL}",
                "--env",
                "AWS_ACCESS_KEY_ID",
                "--env",
                "AWS_SECRET_ACCESS_KEY",
                "-p",
                "127.0.0.1:18333:8333",
                "-v",
                f"{VOLUME}:/data",
                IMAGE,
                "server",
                "-s3",
                "-dir=/data",
                "-ip=127.0.0.1",
                "-ip.bind=0.0.0.0",
            ],
            env=env,
            check=True,
            stdout=subprocess.DEVNULL,
        )
    client = boto3.client(
        "s3",
        endpoint_url="http://127.0.0.1:18333",
        region_name="us-east-1",
        aws_access_key_id=values["access"],
        aws_secret_access_key=values["secret"],
    )
    for attempt in range(45):
        try:
            client.list_buckets()
            break
        except (EndpointConnectionError, ClientError):
            if attempt == 44:
                raise
            time.sleep(2)
    try:
        client.head_bucket(Bucket=BUCKET)
    except ClientError as exc:
        if exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode") != 404:
            raise
        client.create_bucket(Bucket=BUCKET)
    client.put_bucket_versioning(Bucket=BUCKET, VersioningConfiguration={"Status": "Enabled"})
    print(f"Local S3 ready: http://127.0.0.1:18333, bucket {BUCKET}")
    print("Credentials are stored in the ignored local/s3/credentials.json file.")


if __name__ == "__main__":
    main()
