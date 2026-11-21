"""Правила проверки исходных данных: Pandera разрешена в основном ТЗ."""

import argparse
import pandas as pd

from pandera import Check, Column, DataFrameSchema

TARGET = "default.payment.next.month"
FEATURES = (
    ["LIMIT_BAL", "SEX", "EDUCATION", "MARRIAGE", "AGE", "PAY_0"]
    + [f"{prefix}{i}" for prefix in ("BILL_AMT", "PAY_AMT") for i in range(1, 7)]
    + [f"PAY_{i}" for i in range(2, 7)]
)


def get_schema():
    columns = {name: Column(int, nullable=False, coerce=True) for name in FEATURES}
    columns.update(
        {
            "LIMIT_BAL": Column(int, Check.ge(0), nullable=False, coerce=True),
            "AGE": Column(int, Check.in_range(18, 100), nullable=False, coerce=True),
            "SEX": Column(int, Check.isin([1, 2]), nullable=False, coerce=True),
            TARGET: Column(int, Check.isin([0, 1]), nullable=False, coerce=True),
        }
    )
    return DataFrameSchema(columns, strict=False, coerce=True)


def validate_data(data: pd.DataFrame) -> pd.DataFrame:
    return get_schema().validate(data, lazy=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("path")
    args = parser.parse_args()
    data = validate_data(pd.read_csv(args.path))
    print(f"Validation passed: {len(data)} rows")


if __name__ == "__main__":
    main()
