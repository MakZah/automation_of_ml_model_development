"""Verify a disposable Terraform state in the locally running S3-compatible store."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / "local" / "s3"
CONFIG = ROOT / "infrastructure" / "local-state"


def main():
    values = json.loads((LOCAL / "credentials.json").read_text(encoding="utf-8"))
    env = os.environ.copy()
    env.update(
        AWS_ACCESS_KEY_ID=values["access"],
        AWS_SECRET_ACCESS_KEY=values["secret"],
        AWS_EC2_METADATA_DISABLED="true",
        TF_IN_AUTOMATION="true",
    )
    key = f"verification/{uuid.uuid4().hex}/terraform.tfstate"
    with tempfile.TemporaryDirectory(prefix="state-check-", dir=LOCAL) as directory:
        workspace = Path(directory)
        for name in ("writer", "reader"):
            project = workspace / name
            project.mkdir()
            shutil.copy2(CONFIG / "main.tf", project / "main.tf")
            args = [
                "terraform",
                "init",
                "-input=false",
                "-no-color",
                f"-backend-config={CONFIG / 'backend.hcl.example'}",
                f"-backend-config=key={key}",
            ]
            subprocess.run(args, cwd=project, env=env, check=True)
            if name == "writer":
                subprocess.run(
                    ["terraform", "apply", "-auto-approve", "-input=false", "-no-color"],
                    cwd=project,
                    env=env,
                    check=True,
                )
            else:
                result = subprocess.run(
                    ["terraform", "state", "list"],
                    cwd=project,
                    env=env,
                    check=True,
                    capture_output=True,
                    text=True,
                )
                if result.stdout.strip() != "terraform_data.example":
                    raise RuntimeError("The second Terraform workspace could not read remote state")
                print("Independent Terraform workspace read the S3 state successfully.")


if __name__ == "__main__":
    main()
