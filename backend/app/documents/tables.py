from dataclasses import dataclass

import cv2
import numpy as np

from app.adapters.ports import Cell, Table, TextBox

MERGE_GAP = 12
LINE_REACH = 3
ROW_MARGIN = 4
MIN_ROWS = 3
MIN_COLS = 2
VERTICAL_STROKE_DIVISOR = 25
HORIZONTAL_STROKE_DIVISOR = 20
MIN_STROKE = 2
VERTICAL_LINE_COVER = 0.35
HORIZONTAL_LINE_COVER = 0.5
JOINED_CELL_COVER = 0.6
MANY_LINES = 3


@dataclass(frozen=True)
class Grid:
    xs: list[int]
    ys: list[int]
    joined: frozenset[tuple[int, int]]


def _merge(positions: list[int]) -> list[int]:
    groups: list[list[int]] = []
    for position in positions:
        if groups and position - groups[-1][-1] <= MERGE_GAP:
            groups[-1].append(position)
        else:
            groups.append([position])
    return [int(np.mean(group)) for group in groups]


def _line_mask(binary: np.ndarray, kernel: tuple[int, int]) -> np.ndarray:
    opened = cv2.morphologyEx(binary, cv2.MORPH_OPEN, np.ones(kernel, np.uint8))
    reach = (1, 2 * LINE_REACH + 1) if kernel[1] == 1 else (2 * LINE_REACH + 1, 1)
    return cv2.dilate(opened, np.ones(reach, np.uint8)) > 0


def _ink(image: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    return cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]


def _horizontal_lines(ink: np.ndarray) -> list[int]:
    width = ink.shape[1]
    mask = _line_mask(ink, (1, max(width // HORIZONTAL_STROKE_DIVISOR, MIN_STROKE)))
    return _merge(
        [int(y) for y in np.flatnonzero(mask.sum(axis=1) >= width * HORIZONTAL_LINE_COVER)]
    )


def has_lines(image: np.ndarray, rows: int) -> bool:
    count = len(_horizontal_lines(_ink(image)))
    return count > MANY_LINES or count >= rows + 1


def find_grid(image: np.ndarray) -> Grid | None:
    ink = _ink(image)
    height = ink.shape[0]
    vertical = _line_mask(ink, (height // VERTICAL_STROKE_DIVISOR, 1))
    xs = _merge(
        [int(x) for x in np.flatnonzero(vertical.sum(axis=0) > height * VERTICAL_LINE_COVER)]
    )
    ys = _horizontal_lines(ink)
    if len(ys) - 1 < MIN_ROWS or len(xs) - 1 < MIN_COLS:
        return None
    joined = set()
    for row in range(len(ys) - 1):
        top, bottom = ys[row] + ROW_MARGIN, ys[row + 1] - ROW_MARGIN
        for col in range(1, len(xs) - 1):
            segment = vertical[top:bottom, xs[col]]
            if segment.size == 0 or segment.mean() < JOINED_CELL_COVER:
                joined.add((row, col - 1))
    return Grid(xs, ys, frozenset(joined))


def _index(value: float, lines: list[int]) -> int:
    return sum(value > line for line in lines) - 1


def place(boxes: list[TextBox], grid: Grid, header_rows: int) -> Table:
    rows, cols = len(grid.ys) - 1, len(grid.xs) - 1
    run_start = [[0] * cols for _ in range(rows)]
    for row in range(rows):
        for col in range(1, cols):
            joined = (row, col - 1) in grid.joined
            run_start[row][col] = run_start[row][col - 1] if joined else col
    texts: dict[tuple[int, int], list[str]] = {}
    for box in sorted(boxes, key=lambda box: (box.y0, box.x0)):
        row = _index((box.y0 + box.y1) / 2, grid.ys)
        col = _index((box.x0 + box.x1) / 2, grid.xs)
        if 0 <= row < rows and 0 <= col < cols:
            texts.setdefault((row, run_start[row][col]), []).append(box.text)
    cells = tuple(
        Cell(row, col, " ".join(texts.get((row, col), [])), columns=starts.count(col))
        for row, starts in enumerate(run_start)
        for col in sorted(set(starts))
    )
    return Table(header_rows, rows, cols, cells)
