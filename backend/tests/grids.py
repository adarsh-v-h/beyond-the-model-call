from app.adapters.ports import Cell, Table


def table(rows, header_rows=1, **more):
    cells = tuple(Cell(r, c, text) for r, row in enumerate(rows) for c, text in enumerate(row))
    return Table(header_rows, len(rows), len(rows[0]), cells, **more)
