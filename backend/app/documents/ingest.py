from dataclasses import replace
from datetime import date
from pathlib import PurePath

from psycopg import Connection

from app.adapters.ports import Block, Page, Parts, ScanReader
from app.config import Config
from app.documents.blocks import crop, crop_key, save_blocks, to_png
from app.documents.categories import suggest_category
from app.documents.letters import with_letters
from app.documents.pieces import PieceDraft, is_grid, text_blocks
from app.documents.scan_pieces import scan_pieces
from app.documents.straighten import straighten
from app.documents.subjects import load_subjects

DIGITAL_MIN_CHARS = 30


def _is_digital(page: Page) -> bool:
    return len(page.text.strip()) >= DIGITAL_MIN_CHARS


def _straighten_scan(page: Page) -> Page:
    return page if _is_digital(page) else replace(page, image=straighten(page.image))


def _read_blocks(reader: ScanReader, page: Page) -> list[Block]:
    blocks = reader.read(page.image)
    if not _is_digital(page):
        return blocks
    if not blocks or any(block.area is None for block in blocks):
        return text_blocks(page.text)
    return with_letters(blocks, page)


def _mark_grid(block: Block, schemes: list[str]) -> Block:
    if block.table is None:
        return block
    grid = block.kind == "table" and is_grid(block.table.filled(), schemes)
    return replace(block, table=replace(block.table, grid=grid))


def _crop_files(document_id: int, page: Page, blocks: list[Block]) -> list[tuple[str, bytes]]:
    return [
        (key, crop(page.image, block.area))
        for position, block in enumerate(blocks, start=1)
        if (key := crop_key(document_id, page.number, position, block))
    ]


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
            blocks = [
                _mark_grid(block, config.schemes) for block in _read_blocks(parts.scan_reader, page)
            ]
            saved = save_blocks(conn, document_id, page.number, blocks)
            for position, block_id in enumerate(saved, start=1):
                block_ids[page.number, position] = block_id
            files += _crop_files(document_id, page, blocks)
            pieces += scan_pieces(
                title,
                blocks,
                page.number,
                scheme,
                semester,
                spellings,
                subjects,
                config.schemes,
                parts.embedder.count_tokens,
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
