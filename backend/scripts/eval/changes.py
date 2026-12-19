import argparse
import csv
import json
import sys
from pathlib import Path

import httpx

from app.settings import Settings
from scripts.client import TIMEOUT_SECONDS, default_url
from scripts.demo.documents import read_all
from scripts.demo.load import load
from scripts.eval.answers import ask, check, counts_as_call, path_of

QUESTIONS = Path("../eval/changes/questions.csv")
DEMO_FOLDER = Path("../data/demo/documents")
CHANGED_FOLDER = Path("../eval/changes/documents")
KEPT = "exact"


def ask_all(client: httpx.Client, rows: list[dict]) -> list[list]:
    return [ask(client, row) for row in rows]


def build_rows(rows: list[dict], first: list[list], second: list[list]) -> list[dict]:
    result = []
    for row, before_events, after_events in zip(rows, first, second, strict=True):
        result.append(
            {
                "question": row["question"],
                "scheme": row["scheme"],
                "semester": row["semester"],
                "branch": row["branch"],
                "before": row["before"],
                "after": row["after"],
                "changed": row["before"] != row["after"],
                "right_before": check(row["before"], before_events),
                "right_after": check(row["after"], after_events),
                "old_would_be_right": check(row["after"], before_events),
                "path_before": path_of(before_events),
                "path_after": path_of(after_events),
                "kept": path_of(after_events) == KEPT,
            }
        )
    return result


def problems(rows: list[dict]) -> list[str]:
    lines = []
    for row in rows:
        if not row["right_after"]:
            reason = "wrong answer after the change"
        elif row["kept"] and row["changed"]:
            reason = "old answer kept although the right answer changed"
        elif not row["kept"] and not row["changed"]:
            reason = "answer cleared although the right answer did not change"
        else:
            continue
        lines.append(f"{reason}: {row['question']}")
    return lines


def summarize(rows: list[dict]) -> dict:
    changed = [row for row in rows if row["changed"]]
    unchanged = [row for row in rows if not row["changed"]]
    return {
        "rows": len(rows),
        "rows_with_changed_answer": len(changed),
        "right_before": sum(row["right_before"] for row in rows),
        "right_after": sum(row["right_after"] for row in rows),
        "model_calls_before": sum(counts_as_call(row["path_before"]) for row in rows),
        "model_calls_after": sum(counts_as_call(row["path_after"]) for row in rows),
        "changed_rows_kept": sum(row["kept"] for row in changed),
        "changed_rows_cleared": sum(not row["kept"] for row in changed),
        "unchanged_rows_kept": sum(row["kept"] for row in unchanged),
        "unchanged_rows_cleared": sum(not row["kept"] for row in unchanged),
        "never_cleared_wrong_served": sum(
            row["right_before"] and not row["old_would_be_right"] for row in rows
        ),
        "clear_everything_new_calls": len(
            {(r["question"], r["scheme"], r["semester"], r["branch"]) for r in rows}
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Show what happens to saved answers when documents change."
    )
    parser.add_argument("--url", default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    url = args.url or default_url(Settings())
    with QUESTIONS.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    demo = read_all(DEMO_FOLDER)
    try:
        with httpx.Client(base_url=url, timeout=TIMEOUT_SECONDS) as client:
            if client.get("/api/admin/documents").raise_for_status().json():
                print("the server already has documents: use an empty database")
                sys.exit(1)
            load(client, [d for d in demo if d.replaces is None], None)
            first = ask_all(client, rows)
            load(client, [d for d in demo if d.replaces] + read_all(CHANGED_FOLDER), None)
            second = ask_all(client, rows)
    except (httpx.HTTPError, RuntimeError) as error:
        print(f"stopped: {error}")
        sys.exit(1)
    result = build_rows(rows, first, second)
    summary = summarize(result)
    for line in problems(result):
        print(line)
    for key, value in summary.items():
        print(f"{key}: {value}")
    if args.out:
        args.out.write_text(
            json.dumps({"summary": summary, "rows": result}, indent=2), encoding="utf-8"
        )


if __name__ == "__main__":
    main()
