import argparse
from pathlib import Path
import pandas as pd
from sklearn.model_selection import train_test_split
from src.data.validation import TARGET, validate_data


def prepare(input_path, output_dir):
    data = pd.read_csv(input_path).drop_duplicates().drop(columns=["ID"], errors="ignore")
    data = validate_data(data)
    train, test = train_test_split(data, test_size=0.2, random_state=42, stratify=data[TARGET])
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    train.to_csv(output_dir / "train.csv", index=False)
    test.to_csv(output_dir / "test.csv", index=False)
    print(f"train={len(train)}, test={len(test)}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input")
    parser.add_argument("output")
    args = parser.parse_args()
    prepare(args.input, args.output)


if __name__ == "__main__":
    main()
