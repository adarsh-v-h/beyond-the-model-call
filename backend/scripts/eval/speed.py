import argparse
import csv
import json
import statistics
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

from app.db import open_pool
from app.settings import Settings
from scripts.client import TIMEOUT_SECONDS, default_url
from scripts.eval.answers import ask, path_of

QUESTIONS = Path("../eval/changes/questions.csv")
SAVED_REQUESTS = 1000
SAVED_PARALLEL = 20
OFF_TOPIC_REQUESTS = 50
OFF_TOPIC_FIRST_YEAR = 1970
BURST_REQUESTS = 50
BURST_QUESTION = {
    "question": "Can I leave the exam hall in the first hour?",
    "scheme": "2022",
    "semester": 5,
    "branch": "CS",
}
LOG_WAIT_SECONDS = 30
LOG_POLL_SECONDS = 0.2


def timed(client: httpx.Client, row: dict) -> tuple[float, list]:
    start = time.perf_counter()
    events = ask(client, row)
    return (time.perf_counter() - start) * 1000, events


def percentile(values: list[float], share: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(len(ordered) * share))]


def saved_answers(client: httpx.Client, rows: list[dict]) -> dict:
    saved = [row for row in rows if path_of(ask(client, row)) == "exact"]
    work = [saved[i % len(saved)] for i in range(SAVED_REQUESTS)]
    start = time.perf_counter()
    with ThreadPoolExecutor(SAVED_PARALLEL) as pool:
        results = list(pool.map(lambda row: timed(client, row), work))
    seconds = time.perf_counter() - start
    times = [ms for ms, _ in results]
    return {
        "questions": len(saved),
        "requests": len(results),
        "not_exact": sum(path_of(events) != "exact" for _, events in results),
        "median_ms": statistics.median(times),
        "p95_ms": percentile(times, 0.95),
        "slowest_ms": max(times),
        "requests_per_second": len(results) / seconds,
    }


def off_topic(client: httpx.Client) -> dict:
    times = []
    for year in range(OFF_TOPIC_FIRST_YEAR, OFF_TOPIC_FIRST_YEAR + OFF_TOPIC_REQUESTS):
        row = {**BURST_QUESTION, "question": f"Who won the cricket world cup in {year}?"}
        times.append(timed(client, row)[0])
    return {
        "requests": len(times),
        "median_ms": statistics.median(times),
        "p95_ms": percentile(times, 0.95),
    }


def burst(client: httpx.Client, pool) -> dict:
    with pool.connection() as conn:
        before = conn.execute("select coalesce(max(id), 0) from query_log").fetchone()[0]
    barrier = threading.Barrier(BURST_REQUESTS)

    def fire(_: int) -> list:
        barrier.wait()
        return ask(client, BURST_QUESTION)

    with ThreadPoolExecutor(BURST_REQUESTS) as workers:
        results = list(workers.map(fire, range(BURST_REQUESTS)))
    answers = {events[-1][1].get("answer") for events in results if events}
    deadline = time.monotonic() + LOG_WAIT_SECONDS
    while True:
        with pool.connection() as conn:
            logged, calls = conn.execute(
                "select count(*), coalesce(sum(model_calls), 0) from query_log where id > %s",
                (before,),
            ).fetchone()
        if logged >= BURST_REQUESTS or time.monotonic() > deadline:
            break
        time.sleep(LOG_POLL_SECONDS)
    return {
        "requests": BURST_REQUESTS,
        "log_rows": logged,
        "model_calls": int(calls),
        "different_answers": len(answers),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Measure speed and shared model calls.")
    parser.add_argument("--url", default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    settings = Settings()
    url = args.url or default_url(settings)
    with QUESTIONS.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    limits = httpx.Limits(max_connections=max(SAVED_PARALLEL, BURST_REQUESTS))
    pool = open_pool(settings, settings.db_name)
    try:
        with httpx.Client(base_url=url, timeout=TIMEOUT_SECONDS, limits=limits) as client:
            result = {
                "saved_answers": saved_answers(client, rows),
                "off_topic": off_topic(client),
                "same_new_question": burst(client, pool),
            }
    except httpx.HTTPError as error:
        print(f"stopped: {error}")
        sys.exit(1)
    finally:
        pool.close()
    for name, values in result.items():
        print(
            name
            + ": "
            + ", ".join(
                f"{k} {v:.1f}" if isinstance(v, float) else f"{k} {v}" for k, v in values.items()
            )
        )
    if args.out:
        args.out.write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
