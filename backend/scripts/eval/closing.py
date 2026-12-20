import json
import statistics
import time
from pathlib import Path

from app.adapters.ports import ClosingJudge
from app.asking.closing import only_closes
from app.config import load_config
from app.parts import build_parts
from app.settings import Settings
from scripts.eval.speed import percentile

TEST_SET = Path("../eval/closing-test.json")


def timed(judge: ClosingJudge, text: str, minimum: float) -> tuple[float, bool]:
    start = time.perf_counter()
    closes = only_closes(judge, text, minimum)
    return (time.perf_counter() - start) * 1000, closes


def main() -> None:
    rows = json.loads(TEST_SET.read_text(encoding="utf-8"))
    judge = build_parts(Settings(), fake=False).closing_judge
    minimum = load_config().closing_min
    first_ms, _ = timed(judge, rows[0]["text"], minimum)
    results = [(row, *timed(judge, row["text"], minimum)) for row in rows]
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


if __name__ == "__main__":
    main()
