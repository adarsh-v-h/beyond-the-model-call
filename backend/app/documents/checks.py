from typing import Literal

from app.adapters.ports import Cell, Table

type Reason = Literal["unsure", "empty", "joined"]


def reason(cell: Cell, table: Table) -> Reason | None:
    if cell.row < table.header_rows or cell.checked:
        return None
    if cell.unsure:
        return "unsure"
    if not cell.text.strip():
        return "empty" if cell.column == 0 or not table.grid else None
    if cell.rows * cell.columns > 1 and not table.lined:
        return "joined"
    return None


def to_check(table: Table | None) -> int:
    return sum(reason(cell, table) is not None for cell in table.cells) if table else 0
