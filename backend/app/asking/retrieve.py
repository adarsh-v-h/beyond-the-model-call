from dataclasses import dataclass
from datetime import date, datetime

import numpy as np
from psycopg import Connection

from app.audience import Audience, audience_params, fits


@dataclass(frozen=True)
class Hit:
    chunk_id: int
    text: str
    score: float
    audience: Audience
    title: str
    issued_on: date | None
    page_no: int | None
    sample: bool = False


def live(alias: str) -> str:
    return f"({alias}.valid_until is null or {alias}.valid_until > %(now)s)"


def search(
    conn: Connection, vector: np.ndarray, student: Audience, model_name: str, k: int, now: datetime
) -> list[Hit]:
    rows = conn.execute(
        "select c.id, c.text, 1 - (c.embedding <=> %(vector)s) as score, "
        "c.scheme, c.semester, c.branch, d.title, d.issued_on, c.page_no, d.is_sample "
        "from chunks c join documents d on d.id = c.document_id "
        f"where c.status = 'approved' and c.embedding_model = %(model)s and {fits('c')} "
        f"and {live('c')} "
        "and not exists (select 1 from chunk_overrides o join chunks n on n.id = o.new_chunk_id "
        f"where o.old_chunk_id = c.id and n.status = 'approved' and {fits('n')} "
        f"and {live('n')}) "
        "order by c.embedding <=> %(vector)s, c.id limit %(k)s",
        {**audience_params(student), "vector": vector, "model": model_name, "k": k, "now": now},
    ).fetchall()
    return [Hit(row[0], row[1], float(row[2]), Audience(*row[3:6]), *row[6:10]) for row in rows]
