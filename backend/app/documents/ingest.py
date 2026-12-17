from datetime import date
from pathlib import PurePath

import cv2
from psycopg import Connection

from app.adapters.ports import Page, TextBox
from app.documents.categories import suggest_category
from app.documents.pieces import PieceDraft, split_text, suggest_branch, table_pieces
from app.documents.subjects import load_subjects
from app.documents.tables import find_grid, place
from app.parts import Parts

DIGITAL_MIN_CHARS = 30


def _reading_order(boxes: list[TextBox]) -> str:
    text = ""
    last: TextBox | None = None
    for box in sorted(boxes, key=lambda box: (box.y0, box.x0)):
        if last is not None:
            text += "\n" if box.y0 > last.y1 else " "
        text += box.text
        last = box
    return text


def _text_pieces(
    title: str, text: str, page_no: int, scheme: str, semester: str, spellings: dict[str, list[str]]
) -> list[PieceDraft]:
    return [
        PieceDraft(piece, page_no, scheme, semester, suggest_branch(piece, spellings), None)
        for piece in split_text(title, text)
    ]


def _page_pieces(
    conn: Connection, parts: Parts, title: str, page: Page, scheme: str, semester: str
) -> list[PieceDraft]:
    spellings = dict(conn.execute("select code, spellings from branches").fetchall())
    if len(page.text.strip()) >= DIGITAL_MIN_CHARS:
        return _text_pieces(title, page.text, page.number, scheme, semester, spellings)
    boxes = parts.scan_reader.read(page.image)
    grid = find_grid(page.image)
    if grid is not None and len(grid.ys) - 1 >= 3 and len(grid.xs) - 1 >= 2:
        codes = sorted(spellings)
        return table_pieces(title, place(boxes, grid), page.number, codes, load_subjects())
    text = _reading_order(boxes)
    return _text_pieces(title, text, page.number, scheme, semester, spellings)


def ingest(
    conn: Connection,
    parts: Parts,
    data: bytes,
    filename: str,
    title: str,
    issued_on: date,
    uploaded_by: str,
    scheme: str,
    semester: str,
) -> int:
    pages = parts.pdf_reader.pages(data)
    with conn.transaction():
        document_id = conn.execute(
            "insert into documents (title, file_path, uploaded_by, issued_on, status, page_count) "
            "values (%s, '', %s, %s, 'pending', %s) returning id",
            (title, uploaded_by, issued_on, len(pages)),
        ).fetchone()[0]
        key = f"documents/{document_id}/original{PurePath(filename).suffix}"
        conn.execute("update documents set file_path = %s where id = %s", (key, document_id))
        parts.file_store.save(key, data)
        pieces: list[PieceDraft] = []
        for page in pages:
            png = cv2.imencode(".png", cv2.cvtColor(page.image, cv2.COLOR_RGB2BGR))[1]
            parts.file_store.save(f"documents/{document_id}/page-{page.number}.png", png.tobytes())
            pieces += _page_pieces(conn, parts, title, page, scheme, semester)
        vectors = parts.embedder.embed_passages([piece.text for piece in pieces]) if pieces else []
        with conn.cursor() as cursor:
            cursor.executemany(
                "insert into chunks (document_id, scheme, semester, branch, category, text, "
                "page_no, embedding, embedding_model, status) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending')",
                [
                    (
                        document_id,
                        piece.scheme,
                        piece.semester,
                        piece.branch,
                        piece.category or suggest_category(conn, vector),
                        piece.text,
                        piece.page_no,
                        vector,
                        parts.embedder.model_name,
                    )
                    for piece, vector in zip(pieces, vectors, strict=True)
                ],
            )
    return document_id
