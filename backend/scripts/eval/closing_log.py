from psycopg import Connection

from app.asking.closing import NETWORKS
from app.db import open_pool
from app.settings import Settings

HEADER = (
    "event_id",
    "question_id",
    "time",
    "decision",
    "rule",
    *NETWORKS,
    "disagree",
    "text",
    "wrong",
)


def _disagree(votes: dict[str, bool] | None) -> bool:
    return votes is not None and len(set(votes.values())) > 1


def review_rows(conn: Connection) -> list[dict]:
    events = conn.execute(
        "select id, target_id, occurred_at, data from events "
        "where event_name = 'closing.decision' order by id"
    )
    return [
        {
            "event_id": event_id,
            "question_id": question_id,
            "occurred_at": occurred_at,
            **{key: data[key] for key in ("decision", "rule", "scores", "votes", "original")},
        }
        for event_id, question_id, occurred_at, data in events
        if data["decision"] == "thumbs_up" or _disagree(data["votes"])
    ]


def _line(row: dict) -> str:
    scores = row["scores"]
    return "\t".join(
        (
            str(row["event_id"]),
            str(row["question_id"]),
            row["occurred_at"].isoformat(timespec="seconds"),
            row["decision"],
            row["rule"],
            *(f"{scores[name]:.2f}" if scores else "" for name in NETWORKS),
            "yes" if _disagree(row["votes"]) else "no",
            " ".join(row["original"].split()),
            "",
        )
    )


def to_tsv(rows: list[dict]) -> str:
    return "\n".join(("\t".join(HEADER), *map(_line, rows)))


def main() -> None:
    settings = Settings()
    with open_pool(settings, settings.db_name) as pool, pool.connection() as conn:
        print(to_tsv(review_rows(conn)))


if __name__ == "__main__":
    main()
