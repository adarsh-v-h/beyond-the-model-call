import cv2
import numpy as np
from rapidocr import RapidOCR

from app.adapters.ports import Block, TextBox
from app.documents.pieces import find_sections
from app.documents.tables import find_grid, place

TABLE_HEADER_ROWS = 1


def _reading_order(boxes: list[TextBox]) -> str:
    text = ""
    last: TextBox | None = None
    for box in sorted(boxes, key=lambda box: (box.y0, box.x0)):
        if last is not None:
            text += "\n" if box.y0 > last.y1 else " "
        text += box.text
        last = box
    return text


def to_blocks(image: np.ndarray, boxes: list[TextBox]) -> list[Block]:
    if not boxes:
        return []
    grid = find_grid(image)
    if grid is not None:
        return [Block("table", "", place(boxes, grid), TABLE_HEADER_ROWS)]
    blocks = []
    for heading, paragraphs in find_sections(_reading_order(boxes)):
        if heading:
            blocks.append(Block("heading", heading))
        blocks += [Block("text", paragraph) for paragraph in paragraphs]
    return blocks


class RapidOcrReader:
    def __init__(self) -> None:
        self._engine: RapidOCR | None = None

    def read(self, image: np.ndarray) -> list[Block]:
        if self._engine is None:
            self._engine = RapidOCR()
        result = self._engine(cv2.cvtColor(image, cv2.COLOR_RGB2BGR))
        if result.boxes is None:
            return []
        boxes = [
            TextBox(
                text,
                float(box[:, 0].min()),
                float(box[:, 1].min()),
                float(box[:, 0].max()),
                float(box[:, 1].max()),
            )
            for box, text in zip(result.boxes, result.txts, strict=True)
        ]
        return to_blocks(image, boxes)
