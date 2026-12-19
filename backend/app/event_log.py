from typing import Literal

from psycopg import Connection
from psycopg.types.json import Jsonb


def write(
    conn: Connection,
    event_name: str,
    actor_type: Literal["admin", "student", "system"],
    target_type: str,
    target_id: int | None,
    data: dict,
    outcome: Literal["success", "failure"] = "success",
) -> None:
    conn.execute(
        "insert into events (event_name, outcome, actor_type, target_type, target_id, data) "
        "values (%s, %s, %s, %s, %s, %s)",
        (event_name, outcome, actor_type, target_type, target_id, Jsonb(data)),
    )
