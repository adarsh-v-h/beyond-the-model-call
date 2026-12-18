import argparse
import csv
import json
import sys
from pathlib import Path

import httpx

NOT_FOUND = "NOT_FOUND"


def check(expect: str, events: list[tuple[str, dict]]) -> bool:
    if not events:
        return False
    kind, data = events[-1]
    if expect == NOT_FOUND:
        return kind == "fallback" and data.get("kind") == "not_found"
    return kind == "done" and expect.lower() in data.get("answer", "").lower()


def _events(response: httpx.Response) -> list[tuple[str, dict]]:
    events = []
    kind = "message"
    for line in response.iter_lines():
        if line.startswith("event:"):
            kind = line.partition(":")[2].strip()
        elif line.startswith("data:"):
            events.append((kind, json.loads(line.partition(":")[2])))
            kind = "message"
    return events


def _ask(client: httpx.Client, row: dict) -> list[tuple[str, dict]]:
    body = {
        "question": row["question"],
        "scheme": row["scheme"],
        "semester": int(row["semester"]),
        "branch": row["branch"],
    }
    with client.stream("POST", "/api/ask", json=body) as response:
        response.raise_for_status()
        return _events(response)


def _path(events: list[tuple[str, dict]]) -> str:
    return events[-1][1].get("path", "") if events else ""


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask each question and check the answer.")
    parser.add_argument("--file", type=Path, default=Path("../eval/answers.csv"))
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--limit", type=int, default=150, help="most rows that may reach the model")
    args = parser.parse_args()
    with args.file.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    calls = passed = run = 0
    with httpx.Client(base_url=args.url, timeout=300) as client:
        for row in rows:
            if calls >= args.limit:
                break
            try:
                events = _ask(client, row)
            except httpx.HTTPError as error:
                print(f"stopped: {error}")
                sys.exit(1)
            run += 1
            calls += _path(events) == "new"
            ok = check(row["expect"], events)
            passed += ok
            print(f"{'pass' if ok else 'FAIL'} [{_path(events) or '-'}] {row['question']}")
    print(f"passed {passed} of {run}; model calls {calls}; not run {len(rows) - run}")
    if passed < run:
        sys.exit(1)


if __name__ == "__main__":
    main()
