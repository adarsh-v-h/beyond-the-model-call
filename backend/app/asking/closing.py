import json
from pathlib import Path

from app.adapters.ports import ClosingJudge
from app.asking.clean import clean


def load_examples(path: Path) -> list[tuple[str, bool]]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    return [(clean(row["text"]), bool(row["closing"])) for row in rows]


def only_closes(judge: ClosingJudge, question: str, minimum: float) -> bool:
    return "?" not in question and judge.score(clean(question)) >= minimum
