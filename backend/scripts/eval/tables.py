import argparse
import json
from collections.abc import Callable
from dataclasses import dataclass
from io import BytesIO
from itertools import zip_longest
from pathlib import Path

import cv2
import numpy as np
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from reportlab.platypus import Table as DrawnTable

from app.adapters.ports import Block, Cell, Page, Table
from app.documents.letters import with_letters
from app.documents.straighten import straighten
from app.parts import build_parts
from app.settings import Settings

SAME_AS_ABOVE = "^"
SAME_AS_LEFT = "<"
LINE = (0.75, colors.black)
LINE_STYLES = {
    "all": [("GRID", (0, 0), (-1, -1), *LINE)],
    "rows": [("LINEBELOW", (0, 0), (-1, -1), *LINE)],
    "header": [("LINEBELOW", (0, 0), (-1, 0), *LINE)],
    "none": [],
}
MARGIN = 18 * mm
SPACE_ABOVE = 5 * mm
TILT = 2
NOISE = 8
SEED = 7


@dataclass(frozen=True)
class Layout:
    name: str
    lines: str
    table: Table


@dataclass(frozen=True)
class Wrong:
    place: str
    wanted: str
    found: str
    marked: bool


@dataclass(frozen=True)
class Score:
    cells: int
    wrong: list[Wrong]


def _start(rows: list[list[str]], row: int, column: int) -> tuple[int, int]:
    while rows[row][column] in (SAME_AS_ABOVE, SAME_AS_LEFT):
        if rows[row][column] == SAME_AS_ABOVE:
            row -= 1
        else:
            column -= 1
    return row, column


def read_layout(path: Path) -> Layout:
    value = json.loads(path.read_text(encoding="utf-8"))
    rows = value["rows"]
    places: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for row, texts in enumerate(rows):
        for column in range(len(texts)):
            places.setdefault(_start(rows, row, column), []).append((row, column))
    cells = tuple(
        Cell(row, column, rows[row][column], covered[-1][0] - row + 1, covered[-1][1] - column + 1)
        for (row, column), covered in places.items()
    )
    table = Table(value["header_rows"], len(rows), len(rows[0]), cells)
    return Layout(path.stem, value["lines"], table)


def draw(layout: Layout) -> bytes:
    table = layout.table
    texts = [[""] * table.columns for _ in range(table.rows)]
    style = [("VALIGN", (0, 0), (-1, -1), "TOP" if layout.lines == "none" else "MIDDLE")]
    for cell in table.cells:
        texts[cell.row][cell.column] = cell.text
        end = (cell.column + cell.columns - 1, cell.row + cell.rows - 1)
        style.append(("SPAN", (cell.column, cell.row), end))
    drawn = DrawnTable(texts, style=style + LINE_STYLES[layout.lines], hAlign="LEFT")
    fonts = getSampleStyleSheet()
    top = [
        Paragraph("Exam timetable", fonts["Heading2"]),
        Paragraph("All exams are held in the main block.", fonts["BodyText"]),
        Spacer(1, SPACE_ABOVE),
    ]
    buffer = BytesIO()
    SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=MARGIN
    ).build([*top, drawn])
    return buffer.getvalue()


def scan(image: np.ndarray) -> np.ndarray:
    height, width = image.shape[:2]
    turn = cv2.getRotationMatrix2D((width / 2, height / 2), TILT, 1)
    tilted = cv2.warpAffine(image, turn, (width, height), borderValue=(255, 255, 255))
    noise = np.random.default_rng(SEED).normal(0, NOISE, image.shape)
    soft = cv2.GaussianBlur(tilted, (3, 3), 0)
    return np.clip(soft + noise, 0, 255).astype(np.uint8)


def _plain(text: str) -> str:
    return "".join(text.split()).lower()


def _is_marked(cell: Cell, table: Table) -> bool:
    joined = cell.rows * cell.columns > 1 and not table.lined
    return cell.unsure or joined or not cell.text


def score(wanted: Table, found: Table | None) -> Score:
    marks = {}
    for cell in found.cells if found else ():
        for row in range(cell.row, cell.row + cell.rows):
            for column in range(cell.column, cell.column + cell.columns):
                marks[row, column] = _is_marked(cell, found)
    wrong = []
    rows = zip_longest(wanted.filled(), found.filled() if found else [], fillvalue=[])
    for row, (want, have) in enumerate(rows):
        for column, (text, read) in enumerate(zip_longest(want, have, fillvalue="")):
            missing = (row, column) not in marks
            extra = row >= wanted.rows or column >= wanted.columns
            if missing or extra or _plain(text) != _plain(read):
                place = f"row {row + 1}, column {column + 1}"
                wrong.append(Wrong(place, text, read, marks.get((row, column), False)))
    return Score(wanted.rows * wanted.columns, wrong)


def find_table(blocks: list[Block]) -> Table | None:
    tables = [block.table for block in blocks if block.kind == "table" and block.table]
    return max(tables, key=lambda table: table.rows * table.columns, default=None)


def _summary(name: str, scores: list[Score]) -> str:
    cells = sum(result.cells for result in scores)
    wrong = [cell for result in scores for cell in result.wrong]
    unmarked = sum(not cell.marked for cell in wrong)
    return f"{name}: {cells - len(wrong)} of {cells} right, {unmarked} wrong without a mark"


def _score_all(title: str, layouts: list[Layout], read: Callable[[Layout], list[Block]]) -> None:
    print(f"\n{title}")
    scores = []
    for layout in layouts:
        result = score(layout.table, find_table(read(layout)))
        scores.append(result)
        print(_summary(layout.name, [result]))
        for cell in result.wrong:
            mark = "marked" if cell.marked else "NOT MARKED"
            print(f"  {cell.place}: wanted {cell.wanted!r}, found {cell.found!r}, {mark}")
    print(_summary("All", scores))


def main() -> None:
    parser = argparse.ArgumentParser(description="Score table reading on made-up layouts.")
    parser.add_argument("--folder", type=Path, default=Path("../eval/tables"))
    args = parser.parse_args()
    layouts = [read_layout(path) for path in sorted(args.folder.glob("*.json"))]
    parts = build_parts(Settings(), fake=False)

    def page_of(layout: Layout) -> Page:
        return parts.pdf_reader.pages(draw(layout))[0]

    def read_pdf(layout: Layout) -> list[Block]:
        page = page_of(layout)
        return with_letters(parts.scan_reader.read(page.image), page)

    _score_all("PDF, with the letters of the file", layouts, read_pdf)
    _score_all(
        "Scan",
        layouts,
        lambda layout: parts.scan_reader.read(straighten(scan(page_of(layout).image))),
    )


if __name__ == "__main__":
    main()
