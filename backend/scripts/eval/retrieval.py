import argparse
import csv
import re
from dataclasses import dataclass
from pathlib import Path

from app.asking.retrieve import Found, question_words, search
from app.audience import Audience
from app.config import load_config
from app.db import open_pool
from app.parts import build_parts
from app.settings import Settings

THRESHOLDS = [round(0.40 + 0.05 * step, 2) for step in range(9)]
KEEP_TARGET = 0.95


@dataclass(frozen=True)
class Row:
    question: str
    scheme: str
    semester: str
    branch: str
    expected: str


def read_rows(path: Path) -> list[Row]:
    with path.open(encoding="utf-8", newline="") as file:
        return [Row(**record) for record in csv.DictReader(file)]


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def _share(count: int, total: int) -> float:
    return round(count / total, 3) if total else 0.0


def _found_rank(row: Row, ranked: list[tuple[str, float]]) -> int | None:
    needle = _flat(row.expected)
    return next((k for k, (text, _) in enumerate(ranked, start=1) if needle in _flat(text)), None)


def report_ranks(top_k: int) -> tuple[int, ...]:
    return tuple(sorted({rank for rank in (1, 3, top_k) if rank <= top_k}))


def score(rows: list[Row], results: list[list[tuple[str, float]]], ranks: tuple[int, ...]) -> dict:
    on = [(row, ranked) for row, ranked in zip(rows, results, strict=True) if row.expected]
    off = [ranked for row, ranked in zip(rows, results, strict=True) if not row.expected]
    found = [_found_rank(row, ranked) for row, ranked in on]
    found_scores = [
        ranked[rank - 1][1] if rank else None for (_, ranked), rank in zip(on, found, strict=True)
    ]
    best_off = [ranked[0][1] for ranked in off if ranked]
    return {
        "on_topic": len(on),
        "off_topic": len(off),
        "hit_at": {
            k: _share(sum(rank is not None and rank <= k for rank in found), len(on)) for k in ranks
        },
        "thresholds": {
            t: {
                "kept": _share(sum(s is not None and s >= t for s in found_scores), len(on)),
                "noise": _share(sum(s >= t for s in best_off), len(off)),
            }
            for t in THRESHOLDS
        },
    }


def suggest(report: dict) -> float | None:
    kept = [t for t, share in report["thresholds"].items() if share["kept"] >= KEEP_TARGET]
    return max(kept) if kept else None


def _ranked(found: Found) -> list[tuple[str, float]]:
    return [(hit.text, hit.score) for hit in found.hits]


def main() -> None:
    parser = argparse.ArgumentParser(description="Score retrieval and suggest retrieve_min.")
    parser.add_argument("--file", type=Path, default=Path("../eval/retrieval.csv"))
    args = parser.parse_args()
    rows = read_rows(args.file)
    settings = Settings()
    config = load_config()
    by_score = config.model_copy(update={"retrieve_min": 0})
    parts = build_parts(settings, fake=False)
    embedder = parts.embedder
    sent = []
    by_meaning = []
    with open_pool(settings, settings.db_name) as pool, pool.connection() as conn:
        for row in rows:
            vector = embedder.embed_query(row.question)
            student = Audience(row.scheme, row.semester, row.branch)
            words = question_words(row.question)
            now = parts.clock.now()
            model_name = embedder.model_name
            sent.append(_ranked(search(conn, vector, words, student, model_name, config, now)))
            by_meaning.append(_ranked(search(conn, vector, [], student, model_name, by_score, now)))
    ranks = report_ranks(config.top_k + config.word_k)
    report = score(rows, by_meaning, ranks)
    print(f"on-topic rows {report['on_topic']}, off-topic rows {report['off_topic']}")
    for k, share in score(rows, sent, ranks)["hit_at"].items():
        print(f"found in top {k}: {share:.3f}")
    print("threshold  kept   noise")
    for t, share in report["thresholds"].items():
        print(f"{t:.2f}       {share['kept']:.3f}  {share['noise']:.3f}")
    print(f"suggested retrieve_min: {suggest(report)}")


if __name__ == "__main__":
    main()
