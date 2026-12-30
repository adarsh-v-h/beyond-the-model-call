from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import numpy as np
from psycopg import Connection
from psycopg.types.json import Jsonb

from app.adapters.ports import Embedder, Table
from app.config import Config
from app.documents.approve import lock_document
from app.documents.blocks import from_json, read_block, to_json, with_grid
from app.documents.categories import suggest_category
from app.documents.cell_edits import CellChange, CellEdit, apply_edits
from app.documents.checks import to_check
from app.documents.errors import DocumentError, Problem
from app.documents.pieces import PieceDraft
from app.documents.review import block_pieces
from app.documents.scan_pieces import table_drafts
from app.documents.subjects import load_subjects

EDITABLE_KINDS = ("table", "chart")

type Labels = tuple[str | None, str | None, str | None, str | None, datetime | None]


@dataclass(frozen=True)
class _Linked:
    id: int
    text: str
    status: str
    labels: Labels


@dataclass(frozen=True)
class _Plan:
    changed: list[tuple[PieceDraft, _Linked | None]]
    removed: list[int]


def _linked_pieces(conn: Connection, block_id: int) -> list[_Linked]:
    rows = conn.execute(
        "select id, text, status, scheme, semester, branch, category, valid_until "
        "from chunks where block_id = %s order by id",
        (block_id,),
    ).fetchall()
    return [_Linked(*row[:3], labels=row[3:]) for row in rows]


def _is_timetable(drafts: list[PieceDraft]) -> bool:
    return any(draft.category for draft in drafts)


def _group(draft: PieceDraft) -> tuple[str | None, ...]:
    return (draft.scheme, draft.semester, draft.branch) if draft.category else ()


def _plan(linked: list[_Linked], old: list[PieceDraft], new: list[PieceDraft]) -> _Plan:
    left = list(linked)
    unmatched = []
    for draft in new:
        same = next((piece for piece in left if piece.text == draft.text), None)
        if same:
            left.remove(same)
        else:
            unmatched.append(draft)
    made_for = {draft.text: _group(draft) for draft in old}
    waiting: dict[tuple[str | None, ...] | None, deque[_Linked]] = defaultdict(deque)
    for piece in left:
        waiting[made_for.get(piece.text) if _is_timetable(old) else ()].append(piece)
    changed = [
        (draft, group.popleft() if (group := waiting[_group(draft)]) else None)
        for draft in unmatched
    ]
    return _Plan(changed, [piece.id for group in waiting.values() for piece in group])


def _new_labels(
    conn: Connection, draft: PieceDraft, last: _Linked | None, vector: np.ndarray
) -> Labels:
    if draft.category:
        return draft.scheme, draft.semester, draft.branch, draft.category, None
    if last:
        return last.labels
    return None, None, None, suggest_category(conn, vector), None


def _remake_pieces(
    conn: Connection,
    embedder: Embedder,
    document_id: int,
    block_id: int,
    linked: list[_Linked],
    old: list[PieceDraft],
    new: list[PieceDraft],
) -> None:
    plan = _plan(linked, old, new)
    texts = [draft.text for draft, _ in plan.changed]
    vectors = embedder.embed_passages(texts) if texts else []
    last = linked[-1] if linked and not _is_timetable(old) else None
    for (draft, piece), vector in zip(plan.changed, vectors, strict=True):
        if piece:
            conn.execute(
                "update chunks set text = %s, embedding = %s, embedding_model = %s where id = %s",
                (draft.text, vector, embedder.model_name, piece.id),
            )
            continue
        conn.execute(
            "insert into chunks (document_id, page_no, block_id, text, embedding, "
            "embedding_model, scheme, semester, branch, category, valid_until, status) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending')",
            (
                document_id,
                draft.page_no,
                block_id,
                draft.text,
                vector,
                embedder.model_name,
                *_new_labels(conn, draft, last, vector),
            ),
        )
    conn.execute("delete from chunks where id = any(%s)", (plan.removed,))


def edit_table(
    conn: Connection, embedder: Embedder, config: Config, block_id: int, edits: list[CellEdit]
) -> tuple[dict[str, Any], list[CellChange]]:
    row = conn.execute("select document_id, kind from blocks where id = %s", (block_id,)).fetchone()
    if row is None:
        raise DocumentError(Problem.NOT_FOUND, "block not found")
    document_id, kind = row
    if kind not in EDITABLE_KINDS:
        raise DocumentError(Problem.INVALID, "only a table or a chart can be edited")
    lock_document(conn, document_id, "pending")
    title, heading, position, page_no, content = conn.execute(
        "select d.title, b.title, b.position, b.page_no, b.content "
        "from blocks b join documents d on d.id = b.document_id where b.id = %s",
        (block_id,),
    ).fetchone()
    linked = _linked_pieces(conn, block_id)
    spellings = dict(conn.execute("select code, spellings from branches").fetchall())
    subjects = load_subjects()

    def drafts_of(table: Table) -> list[PieceDraft]:
        return table_drafts(
            title,
            kind,
            table,
            heading,
            position,
            page_no,
            None,
            None,
            spellings,
            subjects,
            config.schemes,
            embedder.count_tokens,
        )

    before = from_json(content)
    old = drafts_of(before)
    if old and not linked:
        raise DocumentError(
            Problem.CONFLICT, "this table was merged into other text; edit the text"
        )
    if any(piece.status != "pending" for piece in linked):
        raise DocumentError(
            Problem.CONFLICT,
            "a newer document replaced part of this table; upload the table again",
        )
    edited, changes = apply_edits(before, edits)
    after = with_grid(kind, edited, config.schemes)
    conn.execute(
        "update blocks set content = %s, to_check = %s where id = %s",
        (Jsonb(to_json(after)), to_check(after), block_id),
    )
    if after.filled() != before.filled():
        _remake_pieces(conn, embedder, document_id, block_id, linked, old, drafts_of(after))
    reply = {
        "block": read_block(conn, block_id),
        "pieces": block_pieces(conn, config, block_id),
    }
    return reply, changes
