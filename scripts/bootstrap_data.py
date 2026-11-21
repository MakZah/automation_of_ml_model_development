"""Restore the sample dataset included in Git before running DVC."""

from pathlib import Path
from zipfile import ZipFile


def main():
    destination = Path("data/raw/UCI_Credit_Card.csv")
    if destination.exists():
        print(f"Already present: {destination}")
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile("data/bootstrap/credit_data.zip") as archive:
        with archive.open("UCI_Credit_Card.csv") as source, destination.open("wb") as target:
            target.write(source.read())
    print(f"Restored {destination}")


if __name__ == "__main__":
    main()
