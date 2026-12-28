import numpy as np
import pytest

from app.adapters.ports import Block, Cell, Page, Table, TextBox
from app.documents.letters import with_letters
from tests.grids import table

AREA = (100, 100, 900, 300)
BELOW = (100, 400, 900, 600)


def words_at(text, left=120, top=120, width=2000, height=1000):
    boxes = []
    for i, word in enumerate(text.split()):
        x = (left + 10 * i) * width / 1000
        y = top * height / 1000
        boxes.append(TextBox(word, x, y, x + 8, y + 8))
    return boxes


def page(*words):
    return Page(1, "", np.zeros((1000, 2000, 3), dtype=np.uint8), list(words))


def read(text, pdf, kind="text"):
    blocks = with_letters([Block(kind, text, area=AREA)], page(*words_at(pdf)))
    assert [(block.kind, block.area) for block in blocks] == [(kind, AREA)]
    return blocks[0].text


def cells(rows, pdf, **more):
    blocks = with_letters([Block("table", "", table(rows, **more), AREA)], page(*words_at(pdf)))
    return blocks[0].table, blocks[1:]


def test_a_page_without_words_stays_as_it_was_read():
    blocks = [Block("text", "Fee", area=AREA), Block("table", "", table([["A"]]), AREA)]
    assert with_letters(blocks, page()) == blocks
    assert with_letters([], page()) == []


@pytest.mark.parametrize("kind", ["heading", "text", "caption"])
def test_a_misread_code_gets_the_letters_of_the_pdf(kind):
    assert read("Exam of KBKKK107/207 today", "Exam of BKBKK107/207 today", kind) == (
        "Exam of BKBKK107/207 today"
    )


def test_signs_come_from_the_pdf():
    assert read("At 9:30 don't wait", "At 9.30 don’t wait") == "At 9.30 don’t wait"


def test_list_marks_and_line_breaks_of_the_reader_stay():
    text = "• Bring KBKKK107\n- Phones  are out"
    assert read(text, "Bring BKBKK107 Phones are out") == "• Bring BKBKK107\n- Phones  are out"


def test_a_dropped_sentence_comes_back():
    pdf = "Pay the fee. Late forms are refused."
    assert read("Pay the fee.", pdf) == pdf


def test_a_sentence_the_reader_made_up_goes_away():
    assert read("Pay the fee. Bring two photos.", "Pay the fee.") == "Pay the fee."


@pytest.mark.parametrize("mark", ["•", "-", "–", "*"])
def test_the_list_mark_stays_when_the_words_come_from_the_pdf(mark):
    assert read(f"{mark} Pay fee", "Pay the late fee") == f"{mark} Pay the late fee"
    assert read(f"{mark} Pay fee", "• Pay the late fee") == "• Pay the late fee"


def test_a_minus_without_a_space_is_no_list_mark():
    assert read("-Pay fee", "Pay the late fee") == "Pay the late fee"


def test_words_in_another_order_keep_the_order_of_the_reader():
    assert read("Left side Right side", "Left Right side side") == "Left side Right side"


def test_a_block_without_words_in_its_area_stays_as_it_was_read():
    stamp = Block("table", "", table([["Seal", "2026"]]), BELOW)
    blocks = [Block("text", "Pay fee", area=AREA), stamp]
    assert with_letters(blocks, page(*words_at("Pay fee"))) == blocks


def test_a_table_gets_the_letters_of_the_pdf_and_stays_sure():
    fixed, rest = cells(
        [["Code", "Date"], ["KBKKK107/207", "12-01-2O27"]], "Code Date BKBKK107/207 12-01-2027"
    )
    assert fixed == table([["Code", "Date"], ["BKBKK107/207", "12-01-2027"]])
    assert rest == []


def test_two_codes_that_look_alike_are_never_swapped():
    rows = [["Code"], ["BXK107/207"], ["BKX107/2O7"], ["BXK108/208"]]
    fixed, _ = cells(rows, "Code BKX107/207 BXK108/208 BXK107/207")
    assert [cell.text for cell in fixed.cells] == ["Code", "BXK107/207", "BKX107/207", "BXK108/208"]
    assert not any(cell.unsure for cell in fixed.cells)


def test_a_word_is_used_once_so_a_copied_date_is_marked():
    rows = [["Date", "Code"], ["12-01-2027", "BXX501"], ["12-01-2027", "BXX502"]]
    fixed, _ = cells(rows, "Date Code 12-01-2027 BXX501 BXX502")
    marked = [(cell.row, cell.column) for cell in fixed.cells if cell.unsure]
    assert marked == [(2, 0)]
    assert fixed.filled() == rows


def test_a_merged_cell_needs_its_words_once():
    merged = Table(
        1,
        3,
        2,
        (
            Cell(0, 0, "Date"),
            Cell(0, 1, "Code"),
            Cell(1, 0, "12-01-2027", rows=2),
            Cell(1, 1, "BXX501"),
            Cell(2, 1, "BXX502"),
        ),
        lined=False,
    )
    blocks = [Block("table", "", merged, AREA)]
    assert with_letters(blocks, page(*words_at("Date Code 12-01-2027 BXX501 BXX502"))) == blocks


def test_a_cell_with_a_word_the_pdf_does_not_have_is_marked_and_kept():
    fixed, rest = cells([["Fee", "Note"], ["Rs 500", "-"]], "Fee Note Rs 750 -")
    assert fixed.filled() == [["Fee", "Note"], ["Rs 500", "-"]]
    assert [cell.unsure for cell in fixed.cells] == [False, False, True, False]
    assert [(block.kind, block.text) for block in rest] == [("text", "750")]


def test_signs_alone_are_never_marked():
    fixed, _ = cells([["Fee", "Note"], ["•", "--"]], "Fee Note")
    assert not any(cell.unsure for cell in fixed.cells)


def test_a_cell_that_was_unsure_stays_unsure():
    doubtful = Table(0, 1, 1, (Cell(0, 0, "A101", unsure=True),))
    blocks = [Block("table", "", doubtful, AREA)]
    assert with_letters(blocks, page(*words_at("A101"))) == blocks


def test_codes_broken_over_lines_or_run_together_are_right():
    rows = [["BXA515A/515B/515C", "BXK107 BXK207"]]
    fixed, rest = cells(rows, "BXA515A/ 515B/ 515C BXK107BXK207", header_rows=0)
    assert fixed == table(rows, 0)
    assert rest == []


def test_a_short_number_inside_a_longer_one_is_not_enough():
    fixed, _ = cells([["Seats"], ["48"]], "Seats 1480")
    assert fixed.cells[1] == Cell(1, 0, "48", unsure=True)


def test_blank_cells_stay_blank():
    rows = [["Date", "Code"], ["", "BXX503"]]
    assert cells(rows, "Date Code BXX503") == (table(rows), [])


def test_a_word_the_reader_dropped_from_a_table_comes_after_the_page():
    fixed, rest = cells([["Date", "Code"], ["", "BXX503"]], "Date Code 14-01-2027 BXX503")
    assert fixed.cells[2] == Cell(1, 0, "")
    assert [(block.kind, block.text, block.table) for block in rest] == [
        ("text", "14-01-2027", None)
    ]


def test_a_chart_is_put_right_like_a_table():
    chart = Block("chart", "", table([["Year", "Passed"], ["2O24-25", "78%"]]), AREA)
    fixed = with_letters([chart], page(*words_at("2024-25 78%")))[0]
    assert fixed.kind == "chart"
    assert [(cell.text, cell.unsure) for cell in fixed.table.cells] == [
        ("Year", True),
        ("Passed", True),
        ("2024-25", False),
        ("78%", False),
    ]


def test_words_outside_every_block_become_one_last_text_block():
    blocks = [Block("text", "Pay fee", area=AREA), Block("image", "", area=BELOW)]
    loose = [
        TextBox("Office", 300, 450, 340, 460),
        TextBox("hours", 360, 450, 400, 470),
        TextBox("10-4", 1000, 900, 1040, 920),
    ]
    found = with_letters(blocks, page(*words_at("Pay fee"), *loose))
    assert found == [*blocks, Block("text", "Office hours 10-4", area=(150, 450, 520, 920))]


def test_a_lone_page_number_is_dropped_but_a_lone_word_is_not():
    blocks = [Block("text", "Pay fee", area=AREA)]
    number, word = TextBox("12", 1000, 950, 1010, 960), TextBox("Draft", 1000, 950, 1010, 960)
    assert with_letters(blocks, page(*words_at("Pay fee"), number)) == blocks
    assert with_letters(blocks, page(*words_at("Pay fee"), word))[-1].text == "Draft"
    sign = TextBox("•", 1000, 950, 1010, 960)
    assert with_letters(blocks, page(*words_at("Pay fee"), sign)) == blocks


def test_a_word_in_two_areas_belongs_to_the_smaller_one():
    outer = Block("text", "Rules", area=(0, 0, 1000, 1000))
    inner = Block("table", "", table([["Fee"], ["500"]]), AREA)
    around = TextBox("Rules", 100, 900, 140, 910)
    for blocks in ([outer, inner], [inner, outer]):
        assert with_letters(blocks, page(around, *words_at("Fee 500"))) == blocks


def test_a_word_belongs_to_the_block_that_holds_its_centre():
    first = Block("text", "Pay", area=(100, 100, 200, 200))
    second = Block("text", "fee", area=(200, 100, 300, 200))
    crossing = TextBox("fee", 390, 150, 450, 160)
    pay = TextBox("Pay", 300, 150, 340, 160)
    assert with_letters([first, second], page(pay, crossing)) == [first, second]


def test_an_exact_word_is_never_taken_by_a_close_one():
    fixed, _ = cells([["BXX5101"], ["BXX511"]], "BXX501 BXX511", header_rows=0)
    assert [c.text for c in fixed.cells] == ["BXX501", "BXX511"]


def test_equal_words_go_before_words_with_other_signs():
    assert read("At 9.30 or 9:30", "At 9:30 or 9.30") == "At 9.30 or 9:30"


def test_words_run_together_go_before_a_close_match():
    fixed, _ = cells([["BXK107 BXK207", "BXK108"]], "BXK107BXK207 BXK10B", header_rows=0)
    assert [c.text for c in fixed.cells] == ["BXK107 BXK207", "BXK10B"]


def test_a_dropped_word_that_stands_twice_comes_back():
    assert read("Come at 10", "Come at 10 to 10") == "Come at 10 to 10"


def test_the_area_of_the_last_block_is_rounded():
    blocks = [Block("text", "Pay fee", area=AREA)]
    loose = TextBox("Draft", 1003.2, 950.7, 1010.2, 960.7)
    assert with_letters(blocks, page(*words_at("Pay fee"), loose))[-1].area == (502, 951, 505, 961)


def test_the_edge_of_an_area_counts_as_inside():
    block = Block("text", "Pay", area=(100, 100, 200, 200))
    on_edge = TextBox("Pay", 380, 150, 420, 160)
    assert with_letters([block], page(on_edge)) == [block]


def test_a_copied_date_is_never_changed_into_a_dropped_one():
    rows = [["Date", "Code"], ["12-01-2027", "BXX501"], ["12-01-2027", "BXX502"], ["", "BXX503"]]
    fixed, rest = cells(rows, "Date Code 12-01-2027 BXX501 BXX502 14-01-2027 BXX503")
    assert fixed.filled() == rows
    assert [(cell.row, cell.column) for cell in fixed.cells if cell.unsure] == [(2, 0)]
    assert [block.text for block in rest] == ["14-01-2027"]


@pytest.mark.parametrize(
    ("rows", "pdf", "lost"),
    [
        (
            [["Code", "Fee"], ["BXX501", "500"], ["BXX503", ""]],
            "Code Fee BXX501 500 BXX503 500",
            "500",
        ),
        ([["Code", "Sem"], ["BXX501", ""]], "Code Sem BXX501 5", "5"),
    ],
)
def test_a_short_dropped_value_is_never_hidden_by_other_cells(rows, pdf, lost):
    fixed, rest = cells(rows, pdf)
    assert fixed == table(rows)
    assert [block.text for block in rest] == [lost]


def test_signs_are_never_changed_into_other_signs():
    fixed, _ = cells([["Note"], ["...."]], "Note ...")
    assert fixed.cells[1] == Cell(1, 0, "....")


def test_a_number_with_a_sign_is_no_page_number():
    blocks = [Block("text", "Pay fee", area=AREA)]
    fee = TextBox("750/-", 1000, 950, 1010, 960)
    assert with_letters(blocks, page(*words_at("Pay fee"), fee))[-1].text == "750/-"


@pytest.mark.parametrize(
    ("said", "word", "unsure"),
    [
        ("18-12-2025", "17-12-2025", True),
        ("BXX5100", "BXX510", True),
        ("BXA515A", "BXA575A", True),
        ("12-01-2O27", "12-01-2027", False),
        ("12-01-202", "12-01-2027", False),
        ("KBKKK107", "BKBKK107", False),
    ],
)
def test_a_correction_that_changes_a_digit_is_marked(said, word, unsure):
    fixed, rest = cells([[said]], word, header_rows=0)
    assert fixed.cells == (Cell(0, 0, word, unsure=unsure),)
    assert rest == []


def test_a_text_with_a_changed_digit_takes_the_words_of_the_pdf():
    said = "Paper 1 is on 17-12-2025 and paper 2 on 18-12-2025"
    pdf = "Paper 1 is on 16-12-2025 and paper 2 on 17-12-2025"
    assert read(said, pdf) == pdf


def test_a_part_of_a_date_is_marked_and_the_whole_date_comes_back():
    fixed, rest = cells([["Date"], ["2027"]], "Date 12-01-2027")
    assert fixed.cells[1] == Cell(1, 0, "2027", unsure=True)
    assert [block.text for block in rest] == ["12-01-2027"]


def test_a_value_that_only_looks_like_parts_of_two_words_is_marked():
    fixed, rest = cells([["Seats"], ["1050"]], "Seats BXX510 500")
    assert fixed.cells[1] == Cell(1, 0, "1050", unsure=True)
    assert [block.text for block in rest] == ["BXX510 500"]


def test_a_value_the_reader_split_in_two_is_right():
    rows = [["Fee"], ["Rs 500"]]
    assert cells(rows, "Fee Rs500") == (table(rows), [])


def test_turned_digits_in_a_sentence_come_from_the_pdf():
    assert read("Exam on 21 January", "Exam on 12 January") == "Exam on 12 January"


def test_a_misread_date_that_fits_two_dates_is_marked():
    fixed, rest = cells([["1-12-2025"]], "11-12-2025 21-12-2025", header_rows=0)
    assert fixed.cells[0].unsure
    assert {fixed.cells[0].text, rest[0].text} == {"11-12-2025", "21-12-2025"}


def test_the_same_word_twice_is_no_doubt():
    rows = [["12-01-2O27"], ["12-01-2O27"]]
    fixed, _ = cells(rows, "12-01-2027 12-01-2027", header_rows=0)
    assert fixed == table([["12-01-2027"], ["12-01-2027"]], 0)


def test_a_value_divided_over_two_cells_is_marked():
    fixed, rest = cells([["BXX50", "1"]], "BXX501", header_rows=0)
    assert [cell.unsure for cell in fixed.cells] != [False, False]
    assert cells([["BXX50 1"]], "BXX501", header_rows=0) == (table([["BXX50 1"]], 0), [])


def test_two_misread_dates_that_fit_two_dates_are_both_marked():
    rows = [["1-12-2025"], ["1-12-2025"]]
    fixed, _ = cells(rows, "11-12-2025 21-12-2025", header_rows=0)
    assert [cell.unsure for cell in fixed.cells] == [True, True]
