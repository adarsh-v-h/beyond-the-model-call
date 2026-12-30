from dataclasses import asdict, replace
from typing import Any

import cv2
import numpy as np
from psycopg import Connection
from psycopg.types.json import Jsonb

from app.adapters.ports import Block, BlockKind, Cell, FileStore, Table
from app.documents.checks import reason, to_check
from app.documents.errors import DocumentError, Problem
from app.documents.pieces import is_grid
from app.documents.scan_pieces import FIGURE_KINDS, block_title

AREA_SCALE = 1000
CROP_MARGIN = 8
BLOCK_KEYS = (
    "id",
    "page_no",
    "position",
    "kind",
    "title",
    "area",
    "has_image",
    "to_check",
    "table",
)
BLOCKS = (
    "select id, page_no, position, kind, title, area, image_key is not null, to_check, content "
    "from blocks"
)


def to_json(table: Table) -> dict[str, Any]:
    return {**asdict(table), "cells": [asdict(cell) for cell in table.cells]}


def from_json(value: dict[str, Any]) -> Table:
    return Table(**{**value, "cells": tuple(Cell(**cell) for cell in value["cells"])})


def with_grid(kind: BlockKind, table: Table, schemes: list[str]) -> Table:
    return replace(table, grid=kind == "table" and is_grid(table.filled(), schemes))


def to_png(image: np.ndarray) -> bytes:
    return cv2.imencode(".png", cv2.cvtColor(image, cv2.COLOR_RGB2BGR))[1].tobytes()


def crop(image: np.ndarray, area: tuple[int, int, int, int]) -> bytes:
    height, width = image.shape[:2]
    left, top, right, bottom = area
    x0 = max(left * width // AREA_SCALE - CROP_MARGIN, 0)
    y0 = max(top * height // AREA_SCALE - CROP_MARGIN, 0)
    x1 = min(right * width // AREA_SCALE + CROP_MARGIN, width)
    y1 = min(bottom * height // AREA_SCALE + CROP_MARGIN, height)
    return to_png(image[y0:y1, x0:x1])


def crop_key(document_id: int, page_no: int, position: int, block: Block) -> str | None:
    if block.kind not in FIGURE_KINDS or block.area is None:
        return None
    return f"documents/{document_id}/page-{page_no}-block-{position}.png"


def save_blocks(conn: Connection, document_id: int, page_no: int, blocks: list[Block]) -> list[int]:
    return [
        conn.execute(
            "insert into blocks "
            "(document_id, page_no, position, kind, title, area, text, content, "
            "image_key, to_check) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) returning id",
            (
                document_id,
                page_no,
                position,
                block.kind,
                block_title(blocks, position - 1) if block.kind in FIGURE_KINDS else None,
                list(block.area) if block.area else None,
                block.text,
                Jsonb(to_json(block.table)) if block.table else None,
                crop_key(document_id, page_no, position, block),
                to_check(block.table),
            ),
        ).fetchone()[0]
        for position, block in enumerate(blocks, start=1)
    ]


def _table_reply(table: Table) -> dict[str, Any]:
    return {
        "header_rows": table.header_rows,
        "rows": table.rows,
        "columns": table.columns,
        "grid": table.grid,
        "cells": [
            {
                "row": cell.row,
                "column": cell.column,
                "rows": cell.rows,
                "columns": cell.columns,
                "text": cell.text,
                "read": cell.read,
                "checked": cell.checked,
                "check": reason(cell, table),
            }
            for cell in table.cells
        ],
    }


def _block_reply(row: tuple) -> dict[str, Any]:
    *values, content = row
    table = _table_reply(from_json(content)) if content else None
    return dict(zip(BLOCK_KEYS, (*values, table), strict=True))


def document_blocks(conn: Connection, document_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"{BLOCKS} where document_id = %s and kind = any(%s) order by page_no, position",
        (document_id, list(FIGURE_KINDS)),
    ).fetchall()
    return [_block_reply(row) for row in rows]


def read_block(conn: Connection, block_id: int) -> dict[str, Any]:
    return _block_reply(conn.execute(f"{BLOCKS} where id = %s", (block_id,)).fetchone())


def load_image(conn: Connection, file_store: FileStore, block_id: int) -> bytes:
    row = conn.execute("select image_key from blocks where id = %s", (block_id,)).fetchone()
    if row is None:
        raise DocumentError(Problem.NOT_FOUND, "block not found")
    if row[0] is None:
        raise DocumentError(Problem.NOT_FOUND, "image not found")
    try:
        return file_store.load(row[0])
    except KeyError as error:
        raise DocumentError(Problem.NOT_FOUND, "image not found") from error
