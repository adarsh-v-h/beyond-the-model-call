import json
import statistics
import time
from pathlib import Path

from app.asking.closing import ClosingRule
from app.config import load_config
from app.parts import build_parts
from app.settings import Settings
from scripts.eval.speed import percentile

TEST_SET = Path("../eval/closing-test.json")
EXAMPLES = Path("closing_examples.json")


def timed(rule: ClosingRule, text: str) -> tuple[float, bool]:
    start = time.perf_counter()
    closes = rule.closes(text)
    return (time.perf_counter() - start) * 1000, closes


def main() -> None:
    rows = json.loads(TEST_SET.read_text(encoding="utf-8"))
    examples = json.loads(EXAMPLES.read_text(encoding="utf-8"))
    judge = build_parts(Settings(), fake=False).closing_judge
    rule = ClosingRule(judge, load_config())
    start = time.perf_counter()
    judge.score(rows[0]["text"])
    first_ms = (time.perf_counter() - start) * 1000
    results = [(row, *timed(rule, row["text"])) for row in rows]
    wrong = [row["text"] for row, _, closes in results if closes and not row["closing"]]
    closings = [closes for row, _, closes in results if row["closing"]]
    times = [ms for _, ms, _ in results]
    print(f"wrong thumbs-up: {len(wrong)} of {len(rows) - len(closings)} real messages")
    for text in wrong:
        print(f"  {text}")
    print(f"closings caught: {sum(closings)} of {len(closings)}")
    print(f"first call, which loads the embedder and trains: {first_ms:.0f} ms")
    print(
        f"per message: average {statistics.mean(times):.1f} ms, "
        f"p95 {percentile(times, 0.95):.1f} ms, worst {max(times):.1f} ms"
    )
    needing = [row["text"] for row in examples if not row["closing"]]
    wrong_examples = [text for text in needing if rule.closes(text)]
    print(f"examples needing a reply given a thumbs-up: {len(wrong_examples)} of {len(needing)}")
    for text in wrong_examples:
        print(f"  {text}")


if __name__ == "__main__":
    main()
