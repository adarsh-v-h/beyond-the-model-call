from dataclasses import dataclass
from datetime import date

import numpy as np
from psycopg import Connection

from app.audience import ALL, Audience

FITS = (
    "{p}.scheme in (%(all)s, %(scheme)s) and {p}.semester in (%(all)s, %(semester)s) "
    "and {p}.branch in (%(all)s, %(branch)s)"
)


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


def fits(alias: str) -> str:
    return FITS.format(p=alias)


def audience_params(student: Audience) -> dict:
    return {
        "all": ALL,
        "scheme": student.scheme,
        "semester": student.semester,
        "branch": student.branch,
    }


def search(
    conn: Connection, vector: np.ndarray, student: Audience, model_name: str, k: int
) -> list[Hit]:
    rows = conn.execute(
        "select c.id, c.text, 1 - (c.embedding <=> %(vector)s) as score, "
        "c.scheme, c.semester, c.branch, d.title, d.issued_on, c.page_no, d.is_sample "
        "from chunks c join documents d on d.id = c.document_id "
        f"where c.status = 'approved' and c.embedding_model = %(model)s and {fits('c')} "
        "and not exists (select 1 from chunk_overrides o join chunks n on n.id = o.new_chunk_id "
        f"where o.old_chunk_id = c.id and n.status = 'approved' and {fits('n')}) "
        "order by c.embedding <=> %(vector)s, c.id limit %(k)s",
        {**audience_params(student), "vector": vector, "model": model_name, "k": k},
    ).fetchall()
    return [Hit(row[0], row[1], float(row[2]), Audience(*row[3:6]), *row[6:10]) for row in rows]
