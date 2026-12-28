import pytest

from app.adapters.paddle_text import fix_codes, read_table
from app.adapters.ports import Cell
from app.documents.pieces import row_sentences

FEES = (
    "<fcel>Service<fcel>Regular<fcel>Late<fcel>Last date<nl>"
    "<fcel>Lab registration<fcel>Rs 340<fcel>Rs 515<fcel>18 December 2026<nl>"
    "<fcel>Repeat slot<fcel>Rs 265<fcel>Not allowed<fcel>4 January 2027<nl>"
)
SEATS = (
    "<fcel>Block<fcel>Room<fcel>Morning, 9.30 am<lcel><fcel>Afternoon, 2.00 pm<lcel><nl>"
    "<ucel><ucel><fcel>Semester<fcel>Seats<fcel>Semester<fcel>Seats<nl>"
    "<fcel>A<fcel>A101<fcel>3<fcel>48<fcel>5<fcel>46<nl>"
    "<ucel><fcel>A102<fcel>3<fcel>52<fcel>7<fcel>38<nl>"
    "<fcel>B<fcel>B214<fcel>Closed for repair<lcel><fcel>1<fcel>62<nl>"
)


def sentences(text):
    table = read_table(text)
    return row_sentences(table.filled(), table.header_rows)


def test_a_plain_table_has_one_header_row():
    table = read_table(FEES)
    assert table.filled() == [
        ["Service", "Regular", "Late", "Last date"],
        ["Lab registration", "Rs 340", "Rs 515", "18 December 2026"],
        ["Repeat slot", "Rs 265", "Not allowed", "4 January 2027"],
    ]
    assert (table.header_rows, table.rows, table.columns) == (1, 3, 4)
    assert table.cells[5] == Cell(1, 1, "Rs 340")
    assert len(table.cells) == 12


def test_merged_cells_are_filled_and_a_merged_first_cell_extends_the_header():
    table = read_table(SEATS)
    assert table.filled() == [
        ["Block", "Room", *["Morning, 9.30 am"] * 2, *["Afternoon, 2.00 pm"] * 2],
        ["Block", "Room", "Semester", "Seats", "Semester", "Seats"],
        ["A", "A101", "3", "48", "5", "46"],
        ["A", "A102", "3", "52", "7", "38"],
        ["B", "B214", "Closed for repair", "Closed for repair", "1", "62"],
    ]
    assert (table.header_rows, table.rows, table.columns) == (2, 5, 6)


def test_a_merged_cell_is_kept_once_with_its_size():
    joined = [cell for cell in read_table(SEATS).cells if (cell.rows, cell.columns) != (1, 1)]
    assert joined == [
        Cell(0, 0, "Block", rows=2),
        Cell(0, 1, "Room", rows=2),
        Cell(0, 2, "Morning, 9.30 am", columns=2),
        Cell(0, 4, "Afternoon, 2.00 pm", columns=2),
        Cell(2, 0, "A", rows=2),
        Cell(4, 2, "Closed for repair", columns=2),
    ]


def test_cells_come_row_by_row_and_nothing_is_marked():
    cells = read_table(SEATS).cells
    assert [(cell.row, cell.column) for cell in cells] == sorted(
        (cell.row, cell.column) for cell in cells
    )
    assert not any(cell.unsure or cell.checked or cell.read is not None for cell in cells)


def test_empty_cells_stay_empty_and_short_rows_are_filled_up():
    table = read_table("<fcel>A<fcel>B<fcel>C<nl><fcel>1<ecel><nl>")
    assert table.filled() == [["A", "B", "C"], ["1", "", ""]]
    assert table.header_rows == 1
    assert table.cells[-2:] == (Cell(1, 1, ""), Cell(1, 2, ""))


def test_a_cell_merged_both_ways_takes_the_text_of_its_corner():
    table = read_table("<fcel>A<fcel>B<lcel><nl><fcel>1<ucel><xcel><nl>")
    assert table.filled() == [["A", "B", "B"], ["1", "B", "B"]]
    assert table.cells == (Cell(0, 0, "A"), Cell(0, 1, "B", rows=2, columns=2), Cell(1, 0, "1"))


def test_an_empty_cell_can_be_merged_too():
    table = read_table("<fcel>A<fcel>B<nl><ecel><fcel>x<nl><ucel><fcel>y<nl>")
    assert table.filled() == [["A", "B"], ["", "x"], ["", "y"]]
    assert table.cells[2] == Cell(1, 0, "", rows=2)


@pytest.mark.parametrize(
    ("text", "row", "column"),
    [
        ("<lcel><fcel>B<nl><fcel>1<fcel>2<nl>", 0, 0),
        ("<fcel>A<ucel><nl><fcel>1<fcel>2<nl>", 0, 1),
        ("<fcel>A<xcel><nl><fcel>1<fcel>2<nl>", 0, 1),
        ("<fcel>A<nl><fcel>1<ucel><nl>", 1, 1),
    ],
)
def test_a_merge_with_nothing_to_join_is_an_empty_cell(text, row, column):
    assert Cell(row, column, "") in read_table(text).cells


def test_a_merge_that_is_no_rectangle_becomes_single_cells_to_check():
    table = read_table("<fcel>A<fcel>B<nl><ucel><lcel><nl><fcel>1<fcel>2<nl>")
    assert table.filled() == [["A", "B"], ["A", "A"], ["1", "2"]]
    assert table.cells == (
        Cell(0, 0, "A", unsure=True),
        Cell(0, 1, "B"),
        Cell(1, 0, "A", unsure=True),
        Cell(1, 1, "A", unsure=True),
        Cell(2, 0, "1"),
        Cell(2, 1, "2"),
    )


def test_a_merge_with_a_hole_is_not_a_rectangle_either():
    table = read_table("<fcel>A<lcel><lcel><nl><ucel><fcel>x<ucel><nl>")
    assert table.filled() == [["A", "A", "A"], ["A", "x", "A"]]
    assert [cell.unsure for cell in table.cells] == [True, True, True, True, False, True]


def test_a_merge_both_ways_between_two_cells_joins_the_one_above():
    table = read_table("<fcel>A<fcel>B<nl><fcel>C<xcel><nl>")
    assert table.cells == (Cell(0, 0, "A"), Cell(0, 1, "B", rows=2), Cell(1, 0, "C"))


def test_an_empty_first_cell_does_not_extend_the_header():
    table = read_table("<fcel>A<fcel>B<nl><ecel><fcel>x<nl>")
    assert table.filled() == [["A", "B"], ["", "x"]]
    assert table.header_rows == 1


def test_a_merged_first_cell_further_down_is_no_header():
    table = read_table("<fcel>A<fcel>B<nl><fcel>1<fcel>x<nl><ucel><fcel>y<nl>")
    assert table.filled() == [["A", "B"], ["1", "x"], ["1", "y"]]
    assert table.header_rows == 1


def test_space_around_a_cell_is_dropped():
    table = read_table("<fcel> A <fcel>B<nl>")
    assert table.filled() == [["A", "B"]]
    assert table.header_rows == 1


def test_text_without_cells_is_no_table():
    assert read_table("Registrar (Evaluation)") is None
    assert read_table("") is None


def test_each_row_becomes_a_sentence_with_its_column_names():
    assert sentences(FEES) == [
        "Service: Lab registration; Regular: Rs 340; Late: Rs 515; Last date: 18 December 2026.",
        "Service: Repeat slot; Regular: Rs 265; Late: Not allowed; Last date: 4 January 2027.",
    ]


def test_two_header_rows_are_joined_and_not_repeated():
    assert sentences(SEATS)[0] == (
        "Block: A; Room: A101; Morning, 9.30 am, Semester: 3; Morning, 9.30 am, Seats: 48; "
        "Afternoon, 2.00 pm, Semester: 5; Afternoon, 2.00 pm, Seats: 46."
    )


def test_an_empty_cell_is_written_as_not_given_and_an_empty_row_is_left_out():
    rows = [["Service", "Fee"], ["Slot change", ""], ["", " "], ["", "Rs 85"]]
    assert row_sentences(rows, 1) == [
        "Service: Slot change; Fee: not given.",
        "Service: not given; Fee: Rs 85.",
    ]
    rows = [["Service", "Fee", "Date"], ["Slot", " ", "Monday"]]
    assert row_sentences(rows, 1) == ["Service: Slot; Fee: not given; Date: Monday."]


def test_a_cell_with_two_lines_stays_on_one_line():
    rows = [["Service\nname", "Fee"], ["Slot\nchange", ""], ["Card  copy", "Rs 85"]]
    assert row_sentences(rows, 1) == [
        "Service name: Slot change; Fee: not given.",
        "Service name: Card copy; Fee: Rs 85.",
    ]


def test_an_empty_cell_under_two_header_rows_names_both():
    rows = [["Room", "Morning"], ["Room", "Seats"], ["A101", ""]]
    assert row_sentences(rows, 2) == ["Room: A101; Morning, Seats: not given."]


def test_an_empty_cell_without_a_column_name_is_left_out():
    assert row_sentences([["", "Fee"], ["", "Rs 515"]], 1) == ["Fee: Rs 515."]
    assert row_sentences([["Room", ""]], 1) == ["Room."]
    assert row_sentences([["A", ""], ["", "B"]], 0) == ["A.", "B."]


def test_a_column_without_a_name_gives_only_its_value():
    assert row_sentences([["", "Fee"], ["Late", "Rs 515"]], 1) == ["Late; Fee: Rs 515."]


def test_a_table_with_only_a_header_keeps_its_text():
    assert row_sentences([["Room", "A001"]], 1) == ["Room; A001."]


@pytest.mark.parametrize(
    ("read", "printed"),
    [
        ("IBAIA103/203", "1BAIA103/203"),
        ("IBESC104A", "1BESC104A"),
        ("IB**302 / IBMATC301", "1B**302 / 1BMATC301"),
        ("BAIA103", "BAIA103"),
        ("1BAIA103", "1BAIA103"),
        ("III", "III"),
        ("IBM 360", "IBM 360"),
        ("BIBPLC105", "BIBPLC105"),
        ("2IBAIA103", "2IBAIA103"),
        ("xIBAIA103", "xIBAIA103"),
        ("IBA103", "IBA103"),
        ("IBAIA10", "IBAIA10"),
        ("IBAbc103", "IBAbc103"),
        ("ICS501", "ICS501"),
        ("IBABCDE103", "1BABCDE103"),
        ("IBABCDEF103", "1BABCDEF103"),
        ("IBABCDEFG103", "IBABCDEFG103"),
        ("1BPLC105B/205BIBPLC105E/205E", "1BPLC105B/205B 1BPLC105E/205E"),
        ("IBPHYC102/202IBPHYM102/202", "1BPHYC102/202 1BPHYM102/202"),
        ("1BESC104AIBESC104BIBESC104C", "1BESC104A 1BESC104B 1BESC104C"),
        ("BETCK105IBETCK105J", "BETCK105IBETCK105J"),
    ],
)
def test_a_printed_one_read_as_a_letter_is_put_right_only_before_a_code(read, printed):
    assert fix_codes(read) == printed


def test_a_table_without_header_rows_gives_only_values():
    assert row_sentences([["a", "b"], ["c", "d"]], 0) == ["a; b.", "c; d."]


def test_a_row_that_ends_with_a_stop_gets_no_second_one():
    assert row_sentences([["Rule"], ["Pay online."]], 1) == ["Rule: Pay online."]
