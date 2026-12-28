from dataclasses import replace
from datetime import date
from pathlib import PurePath

from psycopg import Connection

from app.adapters.ports import Block, Page, Parts
from app.config import Config
from app.documents.blocks import crop, crop_key, save_blocks, to_png
from app.documents.categories import suggest_category
from app.documents.pieces import PieceDraft, label_pieces, split_text
from app.documents.scan_pieces import scan_pieces
from app.documents.straighten import straighten
from app.documents.subjects import load_subjects

DIGITAL_MIN_CHARS = 30


def _is_digital(page: Page) -> bool:
    return len(page.text.strip()) >= DIGITAL_MIN_CHARS


def _straighten_scan(page: Page) -> Page:
    return page if _is_digital(page) else replace(page, image=straighten(page.image))


def _crop_files(document_id: int, page: Page, blocks: list[Block]) -> list[tuple[str, bytes]]:
    return [
        (key, crop(page.image, block.area))
        for position, block in enumerate(blocks, start=1)
        if (key := crop_key(document_id, page.number, position, block))
    ]


def _page_pieces(
    parts: Parts,
    config: Config,
    title: str,
    page: Page,
    blocks: list[Block],
    scheme: str,
    semester: str,
    spellings: dict[str, list[str]],
    subjects: dict[tuple[str, str], str],
) -> list[PieceDraft]:
    count = parts.embedder.count_tokens
    if _is_digital(page):
        texts = split_text(title, page.text, count)
        return label_pieces(texts, page.number, scheme, semester, spellings)
    return scan_pieces(
        title, blocks, page.number, scheme, semester, spellings, subjects, config.schemes, count
    )


def ingest(
    conn: Connection,
    parts: Parts,
    config: Config,
    data: bytes,
    filename: str,
    title: str,
    issued_on: date,
    uploaded_by: str,
    scheme: str,
    semester: str,
    is_sample: bool = False,
) -> int:
    pages = [_straighten_scan(page) for page in parts.pdf_reader.pages(data)]
    spellings = dict(conn.execute("select code, spellings from branches").fetchall())
    subjects = load_subjects()
    with conn.transaction():
        document_id = conn.execute(
            "insert into documents "
            "(title, file_path, uploaded_by, issued_on, status, page_count, is_sample) "
            "values (%s, '', %s, %s, 'pending', %s, %s) returning id",
            (title, uploaded_by, issued_on, len(pages), is_sample),
        ).fetchone()[0]
        key = f"documents/{document_id}/original{PurePath(filename).suffix}"
        conn.execute("update documents set file_path = %s where id = %s", (key, document_id))
        files = [(key, data)]
        pieces: list[PieceDraft] = []
        block_ids: dict[tuple[int, int], int] = {}
        for page in pages:
            files.append((f"documents/{document_id}/page-{page.number}.png", to_png(page.image)))
            blocks = [] if _is_digital(page) else parts.scan_reader.read(page.image)
            saved = save_blocks(conn, document_id, page.number, blocks)
            for position, block_id in enumerate(saved, start=1):
                block_ids[page.number, position] = block_id
            files += _crop_files(document_id, page, blocks)
            pieces += _page_pieces(
                parts, config, title, page, blocks, scheme, semester, spellings, subjects
            )
        vectors = parts.embedder.embed_passages([piece.text for piece in pieces]) if pieces else []
        with conn.cursor() as cursor:
            cursor.executemany(
                "insert into chunks (document_id, scheme, semester, branch, category, text, "
                "page_no, block_id, embedding, embedding_model, status) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending')",
                [
                    (
                        document_id,
                        piece.scheme,
                        piece.semester,
                        piece.branch,
                        piece.category or suggest_category(conn, vector),
                        piece.text,
                        piece.page_no,
                        block_ids.get((piece.page_no, piece.block)),
                        vector,
                        parts.embedder.model_name,
                    )
                    for piece, vector in zip(pieces, vectors, strict=True)
                ],
            )
        for file_key, content in files:
            parts.file_store.save(file_key, content)
    return document_id
