"""Emit one dataset row in the JSON schema expected by /predict."""

import csv
import json
from pathlib import Path


with Path("tests/fixtures/credit_sample.csv").open(encoding="utf-8", newline="") as handle:
    row = next(csv.DictReader(handle))
    row.pop("ID", None)
    row.pop("default.payment.next.month", None)
    print(json.dumps({key: float(value) for key, value in row.items()}))
