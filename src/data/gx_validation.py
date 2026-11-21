"""Validate incoming credit data using a Great Expectations suite."""

import argparse

import great_expectations as gx
import great_expectations.expectations as gxe
import pandas as pd

from src.data.validation import FEATURES, TARGET


def validate_with_gx(data: pd.DataFrame):
    """Return the result of running the credit data suite against a dataframe."""
    context = gx.get_context(mode="ephemeral")
    datasource = context.data_sources.add_pandas(name="credit_data")
    asset = datasource.add_dataframe_asset(name="incoming")
    batch_definition = asset.add_batch_definition_whole_dataframe("full_batch")
    suite = context.suites.add(gx.ExpectationSuite(name="credit_data_suite"))
    suite.add_expectation(gxe.ExpectTableRowCountToBeBetween(min_value=1))
    for column in FEATURES + [TARGET]:
        suite.add_expectation(gxe.ExpectColumnToExist(column=column))
        suite.add_expectation(gxe.ExpectColumnValuesToNotBeNull(column=column))
        is_amount = column == "LIMIT_BAL" or column.startswith(("BILL_AMT", "PAY_AMT"))
        types = ["int64", "float64"] if is_amount else ["int64"]
        suite.add_expectation(gxe.ExpectColumnValuesToBeInTypeList(column=column, type_list=types))
    suite.add_expectation(gxe.ExpectColumnValuesToBeBetween(column="LIMIT_BAL", min_value=0))
    suite.add_expectation(
        gxe.ExpectColumnValuesToBeBetween(column="AGE", min_value=18, max_value=100)
    )
    suite.add_expectation(gxe.ExpectColumnValuesToBeInSet(column="SEX", value_set=[1, 2]))
    suite.add_expectation(gxe.ExpectColumnValuesToBeInSet(column=TARGET, value_set=[0, 1]))
    definition = context.validation_definitions.add(
        gx.ValidationDefinition(name="credit_validation", data=batch_definition, suite=suite)
    )
    return definition.run(batch_parameters={"dataframe": data})


def main():
    parser = argparse.ArgumentParser(
        description="Validate a credit dataset using Great Expectations"
    )
    parser.add_argument("path")
    args = parser.parse_args()
    result = validate_with_gx(pd.read_csv(args.path))
    if not result.success:
        for item in result.results:
            if not item.success:
                config = item.expectation_config
                print(f"FAILED: {config.type} {config.kwargs}")
        raise SystemExit("Great Expectations validation failed")
    print(f"GX validation passed: {result.statistics['evaluated_expectations']} checks")


if __name__ == "__main__":
    main()
