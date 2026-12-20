import pytest

from app.adapters.paddle_text import fix_codes, read_table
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


def test_a_plain_table_has_one_header_row():
    rows, header_rows = read_table(FEES)
    assert rows == [
        ["Service", "Regular", "Late", "Last date"],
        ["Lab registration", "Rs 340", "Rs 515", "18 December 2026"],
        ["Repeat slot", "Rs 265", "Not allowed", "4 January 2027"],
    ]
    assert header_rows == 1


def test_merged_cells_are_filled_and_a_merged_first_cell_extends_the_header():
    rows, header_rows = read_table(SEATS)
    assert rows == [
        ["Block", "Room", *["Morning, 9.30 am"] * 2, *["Afternoon, 2.00 pm"] * 2],
        ["Block", "Room", "Semester", "Seats", "Semester", "Seats"],
        ["A", "A101", "3", "48", "5", "46"],
        ["A", "A102", "3", "52", "7", "38"],
        ["B", "B214", "Closed for repair", "Closed for repair", "1", "62"],
    ]
    assert header_rows == 2


def test_empty_cells_stay_empty_and_short_rows_are_filled_up():
    rows, header_rows = read_table("<fcel>A<fcel>B<fcel>C<nl><fcel>1<ecel><nl>")
    assert rows == [["A", "B", "C"], ["1", "", ""]]
    assert header_rows == 1


def test_a_cell_merged_both_ways_takes_the_text_of_its_corner():
    table = read_table("<fcel>A<fcel>B<lcel><nl><fcel>1<ucel><xcel><nl>")
    assert table == ([["A", "B", "B"], ["1", "B", "B"]], 1)


def test_an_empty_first_cell_does_not_extend_the_header():
    assert read_table("<fcel>A<fcel>B<nl><ecel><fcel>x<nl>") == ([["A", "B"], ["", "x"]], 1)


def test_a_merged_first_cell_further_down_is_no_header():
    rows, header_rows = read_table("<fcel>A<fcel>B<nl><fcel>1<fcel>x<nl><ucel><fcel>y<nl>")
    assert rows == [["A", "B"], ["1", "x"], ["1", "y"]]
    assert header_rows == 1


def test_space_around_a_cell_is_dropped():
    assert read_table("<fcel> A <fcel>B<nl>") == ([["A", "B"]], 1)


def test_text_without_cells_is_no_table():
    assert read_table("Registrar (Evaluation)") == ([], 0)
    assert read_table("") == ([], 0)


def test_each_row_becomes_a_sentence_with_its_column_names():
    assert row_sentences(*read_table(FEES)) == [
        "Service: Lab registration; Regular: Rs 340; Late: Rs 515; Last date: 18 December 2026.",
        "Service: Repeat slot; Regular: Rs 265; Late: Not allowed; Last date: 4 January 2027.",
    ]


def test_two_header_rows_are_joined_and_not_repeated():
    assert row_sentences(*read_table(SEATS))[0] == (
        "Block: A; Room: A101; Morning, 9.30 am, Semester: 3; Morning, 9.30 am, Seats: 48; "
        "Afternoon, 2.00 pm, Semester: 5; Afternoon, 2.00 pm, Seats: 46."
    )


def test_empty_cells_and_empty_rows_are_left_out():
    rows = [["Service", "Fee"], ["Slot change", ""], ["", ""], ["Duplicate card", "Rs 85"]]
    assert row_sentences(rows, 1) == [
        "Service: Slot change.",
        "Service: Duplicate card; Fee: Rs 85.",
    ]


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
