import csv
from pathlib import Path

from app.settings import PROJECT_DIR

SUBJECTS_PATH = PROJECT_DIR / "data" / "subjects.csv"


def load_subjects(path: Path = SUBJECTS_PATH) -> dict[tuple[str, str], str]:
    with path.open(newline="", encoding="utf-8") as file:
        return {(row["scheme"], row["code"]): row["name"] for row in csv.DictReader(file)}
