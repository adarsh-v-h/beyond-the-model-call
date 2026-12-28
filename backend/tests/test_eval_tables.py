import json
from pathlib import Path

import pytest

from app.adapters.pdf_reader import PdfiumReader
from app.adapters.ports import Block, Cell, Table
from app.settings import PROJECT_DIR
from scripts.eval.tables import draw, find_table, read_layout, scan, score
from tests.grids import table

LAYOUTS = sorted((PROJECT_DIR / "eval/tables").glob("*.json"))


def layout_file(folder: Path, rows, lines="all"):
    path = folder / "one.json"
    path.write_text(json.dumps({"lines": lines, "header_rows": 1, "rows": rows}))
    return path


def test_marks_in_a_layout_become_merged_cells(tmp_path):
    rows = [["A", "B", "<"], ["1", "x", "<"], ["^", "^", "<"], ["", "y", "z"]]
    layout = read_layout(layout_file(tmp_path, rows))
    assert layout.table.cells == (
        Cell(0, 0, "A"),
        Cell(0, 1, "B", columns=2),
        Cell(1, 0, "1", rows=2),
        Cell(1, 1, "x", rows=2, columns=2),
        Cell(3, 0, ""),
        Cell(3, 1, "y"),
        Cell(3, 2, "z"),
    )


@pytest.mark.parametrize("path", LAYOUTS, ids=lambda path: path.stem)
def test_every_layout_is_whole_and_is_drawn_with_all_its_text(path):
    layout = read_layout(path)
    places = sum(cell.rows * cell.columns for cell in layout.table.cells)
    assert places == layout.table.rows * layout.table.columns
    pages = PdfiumReader().pages(draw(layout))
    assert len(pages) == 1
    drawn = "".join(pages[0].text.split())
    assert all("".join(cell.text.split()) in drawn for cell in layout.table.cells)


def test_there_are_at_least_ten_layouts():
    assert len(LAYOUTS) >= 10


def test_a_scan_has_the_size_of_its_page_and_is_the_same_every_time():
    page = PdfiumReader().pages(draw(read_layout(LAYOUTS[0])))[0].image
    first = scan(page)
    assert first.shape == page.shape
    assert (first != page).any()
    assert (first == scan(page)).all()


def test_a_table_read_right_has_nothing_wrong_whatever_its_spaces():
    wanted = table([["Date", "Code"], ["12-01-2027 Tuesday", ""]])
    found = table([["Date", "CODE"], ["12-01-2027Tuesday", ""]])
    assert score(wanted, found).wrong == []
    assert score(wanted, found).cells == 4


def test_a_wrong_cell_says_if_the_admin_would_see_a_mark():
    wanted = table([["Date", "Code"], ["12-01", "A"], ["", "B"], ["13-01", "C"], ["14-01", "D"]])
    cells = (
        Cell(0, 0, "Date"),
        Cell(0, 1, "Code"),
        Cell(1, 0, "12-01", rows=2),
        Cell(1, 1, "X"),
        Cell(2, 1, "B"),
        Cell(3, 0, ""),
        Cell(3, 1, "Y", unsure=True),
        Cell(4, 0, "14-01"),
        Cell(4, 1, "D"),
    )
    marks = [
        [(one.place, one.marked) for one in score(wanted, Table(1, 5, 2, cells, lined=lined)).wrong]
        for lined in (False, True)
    ]
    rest = [("row 4, column 1", True), ("row 4, column 2", True)]
    assert marks[0] == [("row 2, column 2", False), ("row 3, column 1", True), *rest]
    assert marks[1] == [("row 2, column 2", False), ("row 3, column 1", False), *rest]


def test_missing_and_extra_cells_are_wrong_without_a_mark():
    wanted = table([["Date", "Code"], ["", "A"]])
    assert [one.place for one in score(wanted, table([["Date", "Code"]])).wrong] == [
        "row 2, column 1",
        "row 2, column 2",
    ]
    extra = score(wanted, table([["Date", "Code", ""], ["", "A", ""]])).wrong
    assert [one.place for one in extra] == ["row 1, column 3", "row 2, column 3"]
    assert len(score(wanted, None).wrong) == 4
    assert not any(one.marked for one in score(wanted, None).wrong)


def test_the_largest_table_of_a_page_is_scored():
    small, large = table([["A"]]), table([["A"], ["1"]])
    blocks = [Block("text", "x"), Block("table", "", small), Block("table", "", large)]
    assert find_table(blocks) is large
    assert find_table(blocks[:1]) is None
