from collections import defaultdict
from datetime import datetime, time

from psycopg import Connection

from app.adapters.ports import Embedder
from app.config import INDIA, Config
from app.documents.errors import DocumentError, Problem

MATCH_LIMIT = 3
SIMILARITY_DECIMALS = 3
END_OF_DAY_INDIA = time(23, 59, 59, tzinfo=INDIA)
PIECE_KEYS = (
    "id",
    "page_no",
    "text",
    "scheme",
    "semester",
    "branch",
    "category",
    "status",
    "block_id",
)
MATCH_KEYS = ("id", "document_title", "text", "scheme", "semester", "branch", "similarity")


def _matches(conn: Connection, config: Config, piece_ids: list[int]) -> dict[int, list[dict]]:
    rows = conn.execute(
        "select p.id, m.* from chunks p cross join lateral ("
        "select c.id, d.title, c.text, c.scheme, c.semester, c.branch, "
        "1 - (c.embedding <=> p.embedding) as similarity "
        "from chunks c join documents d on d.id = c.document_id "
        "where c.document_id <> p.document_id and c.embedding_model = p.embedding_model "
        "and c.status = 'approved' and 1 - (c.embedding <=> p.embedding) >= %s "
        "order by similarity desc, c.id limit %s) m "
        "where p.id = any(%s) order by p.id, m.similarity desc, m.id",
        (config.match_min, MATCH_LIMIT, piece_ids),
    ).fetchall()
    matches = defaultdict(list)
    for piece_id, *values, similarity in rows:
        match = (*values, round(similarity, SIMILARITY_DECIMALS))
        matches[piece_id].append(dict(zip(MATCH_KEYS, match, strict=True)))
    return matches


def _read_pieces(conn: Connection, config: Config, where: str, value: int) -> list[dict]:
    rows = conn.execute(
        f"select {', '.join(PIECE_KEYS)} from chunks where {where} order by page_no, id", (value,)
    ).fetchall()
    pieces = [dict(zip(PIECE_KEYS, row, strict=True)) for row in rows]
    matches = _matches(conn, config, [piece["id"] for piece in pieces])
    return [{**piece, "matches": matches.get(piece["id"], [])} for piece in pieces]


def document_pieces(conn: Connection, config: Config, document_id: int) -> list[dict]:
    return _read_pieces(conn, config, "document_id = %s", document_id)


def block_pieces(conn: Connection, config: Config, block_id: int) -> list[dict]:
    return _read_pieces(conn, config, "block_id = %s", block_id)


def _check_editable(conn: Connection, piece_id: int) -> int | None:
    row = conn.execute(
        "select status, block_id from chunks where id = %s for update", (piece_id,)
    ).fetchone()
    if row is None:
        raise DocumentError(Problem.NOT_FOUND, "piece not found")
    if row[0] != "pending":
        raise DocumentError(Problem.CONFLICT, "only pending pieces can be edited")
    return row[1]


def _check_category(conn: Connection, category: str | None) -> None:
    if (
        category is not None
        and not conn.execute("select 1 from categories where name = %s", (category,)).fetchone()
    ):
        raise DocumentError(Problem.INVALID, "unknown category")


def edit_piece(
    conn: Connection,
    embedder: Embedder,
    config: Config,
    piece_id: int,
    values: dict[str, object],
    now: datetime,
) -> dict:
    block_id = _check_editable(conn, piece_id)
    _check_category(conn, values.get("category"))
    changes = dict(values)
    if changes.get("valid_until") is not None:
        changes["valid_until"] = datetime.combine(changes["valid_until"], END_OF_DAY_INDIA)
        if changes["valid_until"] <= now:
            raise DocumentError(Problem.INVALID, "valid_until is in the past")
    if "text" in changes:
        if block_id is not None:
            raise DocumentError(Problem.CONFLICT, "edit the table instead")
        changes["embedding"] = embedder.embed_passages([changes["text"]])[0]
        changes["embedding_model"] = embedder.model_name
    if changes:
        columns = ", ".join(f"{column} = %s" for column in changes)
        conn.execute(f"update chunks set {columns} where id = %s", (*changes.values(), piece_id))
    return _read_pieces(conn, config, "id = %s", piece_id)[0]
