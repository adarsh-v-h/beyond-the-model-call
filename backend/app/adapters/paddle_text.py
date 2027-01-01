import re
from dataclasses import dataclass

from app.adapters.ports import Block, BlockKind, Cell, Table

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

type Place = tuple[int, int]


@dataclass(frozen=True)
class Region:
    label: str
    box: tuple[float, float, float, float]
    score: float


def fix_codes(text: str) -> str:
    text = MISREAD_FIRST_DIGIT.sub("1", text)
    return CODE_RUN.sub(lambda run: JOINED_CODES.sub(r"\1 1", run.group()), text)


def _marked_rows(text: str) -> list[list[tuple[str, str]]]:
    parts = TABLE_MARK.split(text)
    rows: list[list[tuple[str, str]]] = [[]]
    for mark, content in zip(parts[1::2], parts[2::2], strict=True):
        if mark == "nl":
            rows.append([])
        else:
            rows[-1].append((mark, content.strip()))
    return [row for row in rows if row]


def _start_of(mark: str, place: Place, left: list[Place], above: list[Place]) -> Place:
    column = place[1]
    if mark == "lcel" and left:
        return left[-1]
    if mark in ("ucel", "xcel") and column < len(above):
        return above[column]
    return place


def _join(marked_rows: list[list[tuple[str, str]]]) -> dict[Place, list[Place]]:
    groups: dict[Place, list[Place]] = {}
    above: list[Place] = []
    for row, marked_row in enumerate(marked_rows):
        starts: list[Place] = []
        for column, (mark, _) in enumerate(marked_row):
            start = _start_of(mark, (row, column), starts, above)
            groups.setdefault(start, []).append((row, column))
            starts.append(start)
        above = starts
    return groups


def _group_cells(places: list[Place], text: str) -> list[Cell]:
    row, column = places[0]
    rows = places[-1][0] - row + 1
    columns = max(place[1] for place in places) - column + 1
    if len(places) == rows * columns:
        return [Cell(row, column, text, rows, columns)]
    return [Cell(*place, text, unsure=True) for place in places]


def _count_header_rows(marked_rows: list[list[tuple[str, str]]]) -> int:
    for count, row in enumerate(marked_rows):
        if count and row[0][0] != "ucel":
            return count
    return len(marked_rows)


def read_table(text: str) -> Table | None:
    marked_rows = _marked_rows(text)
    if not marked_rows:
        return None
    width = max(len(row) for row in marked_rows)
    cells = [
        Cell(row, column, "")
        for row, marked_row in enumerate(marked_rows)
        for column in range(len(marked_row), width)
    ]
    for (row, column), places in _join(marked_rows).items():
        mark, content = marked_rows[row][column]
        cells += _group_cells(places, content if mark == "fcel" else "")
    cells.sort(key=lambda cell: (cell.row, cell.column))
    return Table(_count_header_rows(marked_rows), len(marked_rows), width, tuple(cells))


def _read_chart(text: str) -> Table:
    lines = [line.split("|") for line in text.splitlines() if line.strip()]
    width = max(len(line) for line in lines)
    cells = tuple(
        Cell(row, column, content.strip())
        for row, line in enumerate(lines)
        for column, content in enumerate(line + [""] * (width - len(line)))
    )
    return Table(CHART_HEADER_ROWS, len(lines), width, cells)


def to_block(label: str, text: str) -> Block | None:
    if label == "image":
        return Block("image", "")
    text = fix_codes(text.strip())
    if label == "number" or not text:
        return None
    if label == "chart":
        return Block("chart", "", _read_chart(text))
    if label == "table" and (table := read_table(text)):
        return Block("table", "", table)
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
