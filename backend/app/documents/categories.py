import numpy as np
from psycopg import Connection

from app.adapters.ports import Embedder


def fill_sample_vectors(conn: Connection, embedder: Embedder) -> int:
    rows = conn.execute(
        "select id, sample_question from category_samples "
        "where embedding is null or embedding_model is distinct from %s order by id",
        (embedder.model_name,),
    ).fetchall()
    if not rows:
        return 0
    vectors = embedder.embed_passages([question for _, question in rows])
    with conn.cursor() as cursor:
        cursor.executemany(
            "update category_samples set embedding = %s, embedding_model = %s where id = %s",
            [
                (vector, embedder.model_name, sample_id)
                for (sample_id, _), vector in zip(rows, vectors, strict=True)
            ],
        )
    return len(rows)


def suggest_category(conn: Connection, vector: np.ndarray) -> str | None:
    row = conn.execute(
        "select category from category_samples where embedding is not null "
        "order by embedding <=> %s limit 1",
        (vector,),
    ).fetchone()
    return row[0] if row else None
