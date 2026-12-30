import re
from dataclasses import dataclass, field

from psycopg import Connection

from app.adapters.ports import Embedder
from app.audience import Audience, audience_params, fits, narrower
from app.config import Config
from app.documents.errors import DocumentError, Problem

TARGET_ACTIONS = ("replace", "update")


@dataclass(frozen=True)
class Action:
    chunk_id: int
    action: str
    target_id: int | None = None


@dataclass(frozen=True)
class ApproveResult:
    invalidated: frozenset[int]
    blocked: frozenset[int]
    answered: tuple[tuple[int, str], ...] = field(default=(), compare=False)


@dataclass(frozen=True)
class _Piece:
    id: int
    document_id: int
    status: str
    text: str
    audience: Audience
    category: str | None

    def has_labels(self) -> bool:
        labels = (self.audience.scheme, self.audience.semester, self.audience.branch, self.category)
        return all(labels)


def _pieces(conn: Connection, where: str, value: object) -> dict[int, _Piece]:
    rows = conn.execute(
        "select id, document_id, status, text, scheme, semester, branch, category from chunks "
        f"where {where} order by id",
        (value,),
    ).fetchall()
    return {
        row[0]: _Piece(row[0], row[1], row[2], row[3], Audience(*row[4:7]), row[7]) for row in rows
    }


def lock_document(conn: Connection, document_id: int, expected: str) -> None:
    row = conn.execute(
        "select status from documents where id = %s for update", (document_id,)
    ).fetchone()
    if row is None:
        raise DocumentError(Problem.NOT_FOUND, "document not found")
    if row[0] != expected:
        raise DocumentError(Problem.CONFLICT, f"document is not {expected}")


def _check(
    conn: Connection, document_id: int, actions: list[Action]
) -> tuple[dict[int, _Piece], dict[int, _Piece]]:
    pieces = _pieces(conn, "document_id = %s and status = 'pending'", document_id)
    if sorted(action.chunk_id for action in actions) != sorted(pieces):
        raise DocumentError(Problem.INVALID, "every pending piece needs one action")
    target_ids = [action.target_id for action in actions if action.target_id is not None]
    targets = _pieces(conn, "id = any(%s)", target_ids)
    for action in actions:
        piece = pieces[action.chunk_id]
        if action.action != "skip" and not piece.has_labels():
            raise DocumentError(Problem.INVALID, f"piece {piece.id} has missing labels")
        if action.action in TARGET_ACTIONS:
            target = targets.get(action.target_id)
            if target is None or target.status != "approved" or target.document_id == document_id:
                raise DocumentError(Problem.INVALID, f"piece {piece.id} needs an approved target")
            if piece.audience != target.audience and not narrower(piece.audience, target.audience):
                raise DocumentError(Problem.INVALID, f"piece {piece.id} is wider than its target")
        elif action.target_id is not None:
            raise DocumentError(Problem.INVALID, f"piece {piece.id} must not have a target")
    return pieces, targets


def _merged_text(target_text: str, piece_text: str) -> str:
    parts = re.split(r"\n[ \t]*\n", piece_text, maxsplit=1)
    return f"{target_text}\n\n{parts[-1]}"


def _ids(conn: Connection, query: str, params: tuple) -> set[int]:
    return {row[0] for row in conn.execute(query, params).fetchall()}


def _invalidate_sourced(conn: Connection, chunk_ids: list[int]) -> set[int]:
    return _ids(
        conn,
        "update answers set is_valid = false "
        "where id in (select answer_id from answer_sources where chunk_id = any(%s)) returning id",
        (chunk_ids,),
    )


def _delete_reports(conn: Connection, answer_ids: set[int]) -> None:
    conn.execute("delete from answer_reports where answer_id = any(%s)", (sorted(answer_ids),))


def _block(conn: Connection, answer_ids: list[int], chunk_id: int) -> set[int]:
    return _ids(
        conn,
        "insert into answer_blocks (answer_id, chunk_id) select unnest(%s::bigint[]), %s "
        "on conflict do nothing returning answer_id",
        (answer_ids, chunk_id),
    )


def _inherit_hiding(conn: Connection, target_id: int, piece_id: int) -> set[int]:
    conn.execute(
        "insert into chunk_overrides (old_chunk_id, new_chunk_id) "
        "select old_chunk_id, %s from chunk_overrides where new_chunk_id = %s "
        "on conflict do nothing",
        (piece_id, target_id),
    )
    return _ids(
        conn,
        "insert into answer_blocks (answer_id, chunk_id) "
        "select answer_id, %s from answer_blocks where chunk_id = %s "
        "on conflict do nothing returning answer_id",
        (piece_id, target_id),
    )


def _replace(
    conn: Connection, piece: _Piece, target: _Piece, invalidated: set[int], blocked: set[int]
) -> None:
    if piece.audience == target.audience:
        conn.execute("update chunks set status = 'replaced' where id = %s", (target.id,))
        invalidated |= _invalidate_sourced(conn, [target.id])
        blocked |= _inherit_hiding(conn, target.id, piece.id)
        return
    conn.execute(
        "insert into chunk_overrides (old_chunk_id, new_chunk_id) values (%s, %s) "
        "on conflict do nothing",
        (target.id, piece.id),
    )
    sourced = _ids(conn, "select answer_id from answer_sources where chunk_id = %s", (target.id,))
    blocked |= _block(conn, sorted(sourced), piece.id)


def _check_saved_questions(
    conn: Connection, config: Config, piece: _Piece, invalidated: set[int], blocked: set[int]
) -> None:
    rows = conn.execute(
        "select distinct a.id, a.scheme, a.semester, a.branch from question_variants q "
        "join answers a on a.id = q.answer_id join chunks c on c.id = %s "
        "where q.embedding_model = c.embedding_model "
        "and 1 - (q.embedding <=> c.embedding) >= %s",
        (piece.id, config.similar_question_min),
    ).fetchall()
    to_block = [row[0] for row in rows if narrower(piece.audience, Audience(*row[1:]))]
    to_invalidate = [row[0] for row in rows if piece.audience == Audience(*row[1:])]
    blocked |= _block(conn, to_block, piece.id)
    _delete_reports(conn, set(to_invalidate))
    invalidated |= _ids(
        conn,
        "update answers set is_valid = false where id = any(%s) and is_valid returning id",
        (to_invalidate,),
    )


def _delete_answered(
    conn: Connection, embedder: Embedder, config: Config, piece_ids: list[int]
) -> tuple[tuple[int, str], ...]:
    if not piece_ids:
        return ()
    questions = conn.execute(
        "select id, cleaned_text, scheme, semester, branch, embedding, embedding_model "
        "from unanswered order by id"
    ).fetchall()
    answered = []
    for question_id, cleaned, *audience, vector, model in questions:
        if vector is None or model != embedder.model_name:
            vector = embedder.embed_query(cleaned)
            conn.execute(
                "update unanswered set embedding = %s, embedding_model = %s where id = %s",
                (vector, embedder.model_name, question_id),
            )
        found = conn.execute(
            "select 1 from chunks c where c.id = any(%(pieces)s) "
            f"and c.embedding_model = %(model)s and {fits('c')} "
            "and 1 - (c.embedding <=> %(vector)s) >= %(min)s limit 1",
            {
                **audience_params(Audience(*audience)),
                "pieces": piece_ids,
                "model": embedder.model_name,
                "vector": vector,
                "min": config.answered_min,
            },
        ).fetchone()
        if found is not None:
            answered.append(question_id)
    rows = conn.execute(
        "delete from unanswered where id = any(%s) returning id, question_text", (answered,)
    ).fetchall()
    return tuple(sorted((row[0], row[1]) for row in rows))


def _detach_block(conn: Connection, piece_id: int) -> None:
    conn.execute(
        "update blocks set to_check = 0 where id = (select block_id from chunks where id = %s)",
        (piece_id,),
    )
    conn.execute(
        "update chunks set block_id = null "
        "where block_id = (select block_id from chunks where id = %s)",
        (piece_id,),
    )


def approve(
    conn: Connection,
    embedder: Embedder,
    config: Config,
    document_id: int,
    actions: list[Action],
) -> ApproveResult:
    invalidated: set[int] = set()
    blocked: set[int] = set()
    with conn.transaction():
        lock_document(conn, document_id, "pending")
        pieces, targets = _check(conn, document_id, actions)
        approved: list[_Piece] = []
        for action in actions:
            piece = pieces[action.chunk_id]
            if action.action == "skip":
                conn.execute("update chunks set status = 'withdrawn' where id = %s", (piece.id,))
                continue
            if action.action == "update":
                text = _merged_text(targets[action.target_id].text, piece.text)
                conn.execute(
                    "update chunks set text = %s, embedding = %s, embedding_model = %s "
                    "where id = %s",
                    (text, embedder.embed_passages([text])[0], embedder.model_name, piece.id),
                )
                _detach_block(conn, piece.id)
            conn.execute("update chunks set status = 'approved' where id = %s", (piece.id,))
            if action.action in TARGET_ACTIONS:
                _replace(conn, piece, targets[action.target_id], invalidated, blocked)
            approved.append(piece)
        for piece in approved:
            _check_saved_questions(conn, config, piece, invalidated, blocked)
        _delete_reports(conn, invalidated)
        answered = _delete_answered(conn, embedder, config, [piece.id for piece in approved])
        conn.execute("update documents set status = 'approved' where id = %s", (document_id,))
    return ApproveResult(frozenset(invalidated), frozenset(blocked), answered)


def _move_document(conn: Connection, document_id: int, old: str, new: str) -> list[int]:
    lock_document(conn, document_id, old)
    conn.execute("update documents set status = %s where id = %s", (new, document_id))
    return sorted(
        _ids(
            conn,
            "update chunks set status = %s where document_id = %s and status = %s returning id",
            (new, document_id, old),
        )
    )


def withdraw(conn: Connection, document_id: int) -> ApproveResult:
    with conn.transaction():
        pieces = _move_document(conn, document_id, "approved", "withdrawn")
        invalidated = _invalidate_sourced(conn, pieces)
        _delete_reports(conn, invalidated)
        blocked = _ids(
            conn, "select answer_id from answer_blocks where chunk_id = any(%s)", (pieces,)
        )
        conn.execute("delete from chunk_overrides where new_chunk_id = any(%s)", (pieces,))
    return ApproveResult(frozenset(invalidated), frozenset(blocked))


def restore(conn: Connection, document_id: int) -> int:
    with conn.transaction():
        pieces = _move_document(conn, document_id, "withdrawn", "pending")
        if not pieces:
            raise DocumentError(Problem.CONFLICT, "document has no pieces to restore")
        conn.execute("delete from answer_blocks where chunk_id = any(%s)", (pieces,))
    return len(pieces)
