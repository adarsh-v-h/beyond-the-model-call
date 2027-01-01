import argparse
import csv
import sys
from collections import Counter
from datetime import date
from pathlib import Path

import httpx

from app.audience import ALL, Audience
from app.documents.pieces import BLANK
from app.settings import Settings
from scripts.client import TIMEOUT_SECONDS, default_url
from scripts.demo.load import Item, finish, upload
from scripts.eval.answers import ask
from scripts.eval.tables import draw, read_layout

NOT_GIVEN = "NOT_GIVEN"
ISSUED_ON = date(2026, 12, 1)
STUDENT = {"scheme": "2022", "semester": "5", "branch": "CS"}


def verdict(expect: str, events: list[tuple[str, dict]]) -> str:
    kind, data = events[-1] if events else ("", {})
    if kind == "fallback":
        given = data.get("kind") == "not_given"
        return "right" if given and expect == NOT_GIVEN else "missed"
    if kind != "done":
        return "failed"
    answer = data.get("answer", "").lower()
    if BLANK in answer:
        sent_on = "exam section" in answer
        return "right" if sent_on and expect == NOT_GIVEN else "missed"
    if expect == NOT_GIVEN:
        return "READ"
    groups = (group.strip().lower().split("|") for group in expect.split("&"))
    return "right" if all(any(text in answer for text in group) for group in groups) else "READ"


def add_layout(client: httpx.Client, path: Path) -> None:
    layout = read_layout(path)
    title = f"Exam timetable {layout.name}"
    audience = Audience(ALL, ALL, ALL)
    item = Item(f"{layout.name}.pdf", lambda: draw(layout), title, ISSUED_ON, audience, None, True)
    finish(client, upload(client, item), item)


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask for values that a table leaves blank.")
    parser.add_argument("--file", type=Path, default=Path("../eval/blanks.csv"))
    parser.add_argument("--folder", type=Path, default=Path("../eval/tables"))
    parser.add_argument("--url", default=None)
    parser.add_argument("--loaded", action="store_true", help="the layouts are already uploaded")
    args = parser.parse_args()
    with args.file.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    counts: Counter[str] = Counter()
    url = args.url or default_url(Settings())
    with httpx.Client(base_url=url, timeout=TIMEOUT_SECONDS) as client:
        if not args.loaded:
            for name in dict.fromkeys(row["layout"] for row in rows):
                add_layout(client, args.folder / f"{name}.json")
        for row in rows:
            events = ask(client, {**STUDENT, "question": row["question"]})
            result = verdict(row["expect"], events)
            counts[result] += 1
            data = events[-1][1] if events else {}
            shown = data.get("answer") or data.get("kind") or "-"
            print(f"{result:6} {row['question']} -> {shown}")
    print(", ".join(f"{name} {count}" for name, count in counts.items()))
    print("READ: an answer that a person must compare with the table")
    if counts["READ"] or counts["failed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
