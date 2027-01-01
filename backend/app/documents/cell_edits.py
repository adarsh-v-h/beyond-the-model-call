from dataclasses import dataclass, replace
from typing import Literal

from app.adapters.ports import Cell, Table
from app.documents.errors import DocumentError, Problem


@dataclass(frozen=True)
class CellEdit:
    row: int
    column: int
    action: Literal["text", "checked", "split"]
    text: str = ""


@dataclass(frozen=True)
class CellChange:
    row: int
    column: int
    action: Literal["text", "checked", "split"]
    old: str
    new: str


def _find_cell(table: Table, edit: CellEdit) -> Cell:
    for cell in table.cells:
        if (cell.row, cell.column) == (edit.row, edit.column):
            return cell
    raise DocumentError(Problem.INVALID, f"no cell starts at row {edit.row}, column {edit.column}")


def _write(cell: Cell, text: str) -> Cell:
    first = cell.text if cell.read is None else cell.read
    is_first = text == " ".join(first.split())
    return replace(cell, text=text, read=None if is_first else first, checked=True)


def _split(cell: Cell) -> list[Cell]:
    if cell.rows * cell.columns == 1:
        raise DocumentError(
            Problem.INVALID, f"the cell at row {cell.row}, column {cell.column} is not joined"
        )
    places = [
        (row, column)
        for row in range(cell.row, cell.row + cell.rows)
        for column in range(cell.column, cell.column + cell.columns)
    ]
    first = replace(cell, rows=1, columns=1, checked=False)
    return [first, *(Cell(row, column, "") for row, column in places[1:])]


def _edited(cell: Cell, edit: CellEdit) -> list[Cell]:
    if edit.action == "split":
        return _split(cell)
    if edit.action == "text":
        return [_write(cell, edit.text)]
    return [replace(cell, checked=True)]


def apply_edits(table: Table, edits: list[CellEdit]) -> tuple[Table, list[CellChange]]:
    changes = []
    for edit in edits:
        cell = _find_cell(table, edit)
        edited = _edited(cell, edit)
        cells = [other for other in table.cells if other is not cell] + edited
        cells.sort(key=lambda cell: (cell.row, cell.column))
        table = replace(table, cells=tuple(cells))
        changes.append(CellChange(edit.row, edit.column, edit.action, cell.text, edited[0].text))
    return table, changes
