import re
from dataclasses import dataclass

from app.adapters.ports import Block, BlockKind

MISREAD_FIRST_DIGIT = re.compile(r"(?<![A-Za-z0-9])I(?=B[A-Z*]{2,6}\d{3})")
CODE_RUN = re.compile(r"(?<![A-Za-z0-9])1B[A-Z0-9/]*")
JOINED_CODES = re.compile(r"(\d{3}[A-Z]?)I(?=B[A-Z]{2,5}\d{3})")
TABLE_MARK = re.compile(r"<(fcel|ecel|lcel|ucel|xcel|nl)>")
LABEL_KINDS: dict[str, BlockKind] = {
    "doc_title": "heading",
    "paragraph_title": "heading",
    "figure_title": "caption",
}
CHART_HEADER_ROWS = 1
COVERED_SHARE = 0.8


@dataclass(frozen=True)
class Region:
    label: str
    box: tuple[float, float, float, float]
    score: float


def fix_codes(text: str) -> str:
    text = MISREAD_FIRST_DIGIT.sub("1", text)
    return CODE_RUN.sub(lambda run: JOINED_CODES.sub(r"\1 1", run.group()), text)


def _fill_rows(rows: list[list[str]]) -> list[list[str]]:
    width = max((len(row) for row in rows), default=0)
    return [row + [""] * (width - len(row)) for row in rows]


def _marked_rows(text: str) -> list[list[tuple[str, str]]]:
    parts = TABLE_MARK.split(text)
    rows: list[list[tuple[str, str]]] = [[]]
    for mark, content in zip(parts[1::2], parts[2::2], strict=True):
        if mark == "nl":
            rows.append([])
        else:
            rows[-1].append((mark, content.strip()))
    return [row for row in rows if row]


def _cell_text(mark: str, content: str, left: list[str], above: list[str]) -> str:
    if mark == "fcel":
        return content
    if mark == "lcel" and left:
        return left[-1]
    if mark in ("ucel", "xcel") and len(left) < len(above):
        return above[len(left)]
    return ""


def _count_header_rows(marked_rows: list[list[tuple[str, str]]]) -> int:
    for count, row in enumerate(marked_rows):
        if count and row[0][0] != "ucel":
            return count
    return len(marked_rows)


def read_table(text: str) -> tuple[list[list[str]], int]:
    marked_rows = _marked_rows(text)
    rows: list[list[str]] = []
    for marked_row in marked_rows:
        above = rows[-1] if rows else []
        row: list[str] = []
        for mark, content in marked_row:
            row.append(_cell_text(mark, content, row, above))
        rows.append(row)
    return _fill_rows(rows), _count_header_rows(marked_rows)


def _read_chart(text: str) -> list[list[str]]:
    lines = [line for line in text.splitlines() if line.strip()]
    return _fill_rows([[cell.strip() for cell in line.split("|")] for line in lines])


def to_block(label: str, text: str) -> Block | None:
    if label == "image":
        return Block("image", "")
    text = fix_codes(text.strip())
    if label == "number" or not text:
        return None
    if label == "chart":
        return Block("chart", "", _read_chart(text), CHART_HEADER_ROWS)
    if label == "table":
        rows, header_rows = read_table(text)
        if rows:
            return Block("table", "", rows, header_rows)
    return Block(LABEL_KINDS.get(label, "text"), text)


def _area(box: tuple[float, float, float, float]) -> float:
    x0, y0, x1, y1 = box
    return max(x1 - x0, 0) * max(y1 - y0, 0)


def _is_covered(region: Region, other: Region) -> bool:
    if other.label == "image" and region.label != "image":
        return False
    x0, y0, x1, y1 = region.box
    other_x0, other_y0, other_x1, other_y1 = other.box
    shared = _area((max(x0, other_x0), max(y0, other_y0), min(x1, other_x1), min(y1, other_y1)))
    if shared <= COVERED_SHARE * _area(region.box):
        return False
    return shared < COVERED_SHARE * _area(other.box) or other.score > region.score


def keep_regions(regions: list[Region]) -> list[Region]:
    return [
        region for region in regions if not any(_is_covered(region, other) for other in regions)
    ]
