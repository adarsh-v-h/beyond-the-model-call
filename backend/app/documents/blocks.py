from dataclasses import asdict
from typing import Any

import cv2
import numpy as np
from psycopg import Connection
from psycopg.types.json import Jsonb

from app.adapters.ports import Block, Cell, Table
from app.documents.checks import to_check
from app.documents.scan_pieces import FIGURE_KINDS, block_title

AREA_SCALE = 1000
CROP_MARGIN = 8


def to_json(table: Table) -> dict[str, Any]:
    return {**asdict(table), "cells": [asdict(cell) for cell in table.cells]}


def from_json(value: dict[str, Any]) -> Table:
    return Table(**{**value, "cells": tuple(Cell(**cell) for cell in value["cells"])})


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
