from pathlib import Path
import matplotlib

import matplotlib.pyplot as plt
import pandas as pd
from src.data.validation import TARGET

matplotlib.use("Agg")


def main():
    data = pd.read_csv("data/raw/UCI_Credit_Card.csv")
    output = Path("reports")
    output.mkdir(exist_ok=True)
    with (output / "eda.txt").open("w", encoding="utf-8") as file:
        file.write(f"Shape: {data.shape}\n\nMissing values:\n{data.isna().sum()}\n\n")
        file.write(f"Target distribution:\n{data[TARGET].value_counts(normalize=True)}\n\n")
        file.write(data.describe().to_string())
    data.groupby("AGE")[TARGET].mean().plot(title="Default rate by age")
    plt.ylabel("Default rate")
    plt.savefig(output / "eda_age.png", bbox_inches="tight")
    plt.close()
    print("EDA saved to reports/")


if __name__ == "__main__":
    main()
