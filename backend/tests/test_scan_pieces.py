from app.adapters.fakes import FakeEmbedder
from app.adapters.ports import Block
from app.documents.scan_pieces import scan_pieces, table_drafts
from tests.grids import table

SPELLINGS = {"CS": ["cse", "cs"], "EC": ["ece", "ec"]}
SCHEMES = ["2022", "2025"]
SUBJECTS = {("2022", "BCS501"): "Software Engineering"}
FEES = Block(
    "table", "", table([["Service", "Late"], ["Repeat slot", "Rs 515"], ["Slot", "Rs 290"]])
)
TIMES = Block(
    "table",
    "",
    table(
        [
            ["Date, Day", "B.E. (2022 Scheme)"],
            ["Date, Day", "V"],
            ["Date, Day", "2.00pm to 5.00pm"],
            ["12-01-2027, Tuesday", "B**501"],
        ],
        3,
    ),
)
CHART = Block("chart", "", table([["Year", "Passed"], ["2023", "71%"], ["2024", "78%"]]))
FEE_ROWS = "Service: Repeat slot; Late: Rs 515.\n\nService: Slot; Late: Rs 290."


def read(*blocks, semester="5"):
    count = FakeEmbedder().count_tokens
    return scan_pieces(
        "Notice", list(blocks), 4, "2022", semester, SPELLINGS, SUBJECTS, SCHEMES, count
    )


def texts(*blocks):
    return [piece.text for piece in read(*blocks)]


def test_nothing_read_gives_no_piece():
    assert read() == []
    assert read(Block("image", "")) == []


def test_a_labelled_heading_starts_a_piece_whatever_its_shape():
    long = "Rules for every student who writes a laboratory examination this year."
    assert texts(
        Block("heading", long),
        Block("text", "Bring the hall ticket."),
        Block("heading", "fees"),
        Block("text", "Pay online."),
    ) == [f"Notice\n{long}\n\nBring the hall ticket.", "Notice\nfees\n\nPay online."]


def test_short_text_that_looks_like_a_heading_stays_text():
    assert texts(
        Block("heading", "Rooms"),
        Block("text", "Block A opens"),
        Block("text", "Show your ticket."),
    ) == ["Notice\nRooms\n\nBlock A opens\n\nShow your ticket."]


def test_lines_of_one_block_are_joined():
    assert texts(Block("heading", "Late\nfee"), Block("text", "Pay before\n5 January.")) == [
        "Notice\nLate fee\n\nPay before 5 January."
    ]


def test_a_table_is_its_own_piece_under_its_heading():
    assert texts(
        Block("heading", "Fees"),
        Block("text", "All fees:"),
        FEES,
        Block("text", "No fee is returned."),
    ) == [
        "Notice\nFees\n\nAll fees:\n\nNo fee is returned.",
        f"Notice\nFees\n\n{FEE_ROWS}",
    ]


def test_a_table_takes_the_caption_after_it_then_the_one_before_then_the_heading():
    heading, before, after = (
        Block("heading", "Fees"),
        Block("caption", "Table 1. Regular"),
        Block("caption", "Table 2. Late"),
    )
    assert texts(heading, before, FEES, after)[-1] == f"Notice\nTable 2. Late\n\n{FEE_ROWS}"
    assert texts(heading, before, FEES)[-1] == f"Notice\nTable 1. Regular\n\n{FEE_ROWS}"
    assert texts(heading, FEES)[-1] == f"Notice\nFees\n\n{FEE_ROWS}"
    assert texts(FEES) == [f"Notice\n\n{FEE_ROWS}"]


def test_pieces_of_tables_and_charts_name_their_place_on_the_page():
    text = Block("text", "The office is open.")
    pieces = read(text, CHART, text, FEES, TIMES)
    assert [piece.block for piece in pieces] == [None, 4, 5, 5, 2]


def test_a_table_in_two_pieces_names_the_same_place_twice():
    rows = [["Room", "Note"], *[[f"R{i}", "word " * 48 + "end"] for i in range(8)]]
    pieces = read(Block("heading", "Rooms"), Block("table", "", table(rows)))
    assert [piece.block for piece in pieces] == [2, 2]


def test_a_caption_before_text_is_a_heading_when_it_has_the_shape_of_one():
    late = Block("text", "Pay the late fee online.")
    rules = Block("text", "Carry the hall ticket.")
    heading = Block("heading", "Hall rules")
    assert texts(heading, rules, Block("caption", "Late fee"), late) == [
        "Notice\nHall rules\n\nCarry the hall ticket.",
        "Notice\nLate fee\n\nPay the late fee online.",
    ]
    assert texts(heading, rules, Block("caption", "Fees are due soon."), late) == [
        "Notice\nHall rules\n\nCarry the hall ticket.\n\nFees are due soon.\n\n"
        "Pay the late fee online."
    ]


def test_a_caption_beside_a_table_a_chart_or_an_image_stays_a_caption():
    rules = Block("text", "Carry the hall ticket.")
    heading = Block("heading", "Hall rules")
    for block in (FEES, CHART, Block("image", "")):
        found = texts(heading, block, Block("caption", "Late fee"), rules)
        assert found[0] == "Notice\nHall rules\n\nLate fee\n\nCarry the hall ticket."


def test_a_caption_before_a_heading_or_another_caption_stays_a_caption():
    rules = Block("text", "Carry the hall ticket.")
    late = Block("caption", "Late fee")
    top = Block("heading", "Hall rules")
    assert texts(top, rules, late, Block("heading", "Steps"), Block("text", "Pay online.")) == [
        "Notice\nHall rules\n\nCarry the hall ticket.\n\nLate fee",
        "Notice\nSteps\n\nPay online.",
    ]
    assert texts(rules, late, Block("caption", "Fees are due soon."), rules) == [
        "Notice\n\nCarry the hall ticket.\n\nLate fee\n\nFees are due soon.\n\n"
        "Carry the hall ticket."
    ]


def test_a_caption_that_became_a_heading_names_the_table_further_down():
    found = texts(Block("caption", "Late fee"), Block("text", "Pay online."), FEES)
    assert found == ["Notice\nLate fee\n\nPay online.", f"Notice\nLate fee\n\n{FEE_ROWS}"]


def test_a_chart_with_dates_is_never_read_as_a_timetable():
    chart = Block("chart", "", table([["Date", "Passed"], ["12-01-2027", "71%"]]))
    assert texts(chart) == ["Notice\n\nDate: 12-01-2027; Passed: 71%."]


def test_the_pieces_of_one_table_can_be_made_without_the_page():
    count = FakeEmbedder().count_tokens
    page = read(Block("heading", "Fees"), Block("text", "All fees:"), FEES, TIMES, CHART)
    rest = (4, "2022", "5", SPELLINGS, SUBJECTS, SCHEMES, count)
    alone = [
        *table_drafts("Notice", "table", FEES.table, "Fees", 3, *rest),
        *table_drafts("Notice", "table", TIMES.table, "Fees", 4, *rest),
        *table_drafts("Notice", "chart", CHART.table, "Fees", 5, *rest),
    ]
    assert alone == page[1:]


def test_a_caption_without_text_after_it_is_never_lost():
    rules = Block("text", "Carry the hall ticket.")
    assert texts(rules, Block("caption", "Late fee")) == [
        "Notice\n\nCarry the hall ticket.\n\nLate fee"
    ]


def test_a_long_table_is_cut_between_rows_and_repeats_the_heading():
    rows = [["Room", "Note"], *[[f"R{i}", "word " * 48 + "end"] for i in range(8)]]
    pieces = texts(Block("heading", "Rooms"), Block("table", "", table(rows)))
    assert len(pieces) == 2
    assert all(piece.startswith("Notice\nRooms\n\nRoom: R") for piece in pieces)
    assert all(piece.endswith("end.") for piece in pieces)
    assert sum(piece.count("Room: R") for piece in pieces) == 8


def test_a_timetable_gives_one_piece_per_branch_and_keeps_its_labels():
    title = Block("caption", "Time table of the examination in January 2027")
    pieces = read(title, TIMES)
    assert [(p.scheme, p.semester, p.branch) for p in pieces[1:]] == [
        ("2022", "5", "CS"),
        ("2022", "5", "EC"),
    ]
    assert pieces[0].text == "Notice\n\nTime table of the examination in January 2027"
    assert pieces[1].text.endswith("12-01-2027, Tuesday: BCS501 Software Engineering")
    assert pieces[1].category == "Timetable and hall ticket"


def test_a_chart_is_its_own_piece_under_the_caption_after_it():
    assert texts(
        Block("heading", "Results"),
        Block("text", "The chart shows the last two years."),
        CHART,
        Block("caption", "Figure 1. Students who passed"),
    ) == [
        "Notice\nResults\n\nThe chart shows the last two years.\n\nFigure 1. Students who passed",
        "Notice\nFigure 1. Students who passed\n\nYear: 2023; Passed: 71%.\n\n"
        "Year: 2024; Passed: 78%.",
    ]


def test_a_chart_takes_the_caption_before_it_or_else_the_heading():
    before = texts(Block("caption", "Pass rates"), CHART, Block("text", "The office is open."))
    assert before[-1].startswith("Notice\nPass rates\n\nYear: 2023")
    heading = texts(Block("heading", "Results"), Block("text", "See below."), CHART)
    assert heading[-1].startswith("Notice\nResults\n\nYear: 2023")
    assert texts(CHART)[0].startswith("Notice\n\nYear: 2023")


def test_pieces_carry_the_page_the_given_labels_and_a_suggested_branch():
    (piece,) = read(Block("text", "The CSE project is due on 10 January."))
    assert (piece.page_no, piece.scheme, piece.semester, piece.branch, piece.category) == (
        4,
        "2022",
        "5",
        "CS",
        None,
    )


def test_the_caption_after_a_chart_wins_over_the_one_before():
    found = texts(Block("caption", "Before"), CHART, Block("caption", "After\nthe chart"))
    assert found[-1].startswith("Notice\nAfter the chart\n\nYear: 2023")


def test_a_caption_further_away_does_not_name_a_chart():
    far = texts(CHART, Block("text", "The office is open."), Block("caption", "Figure 2. A map"))
    assert far[-1].startswith("Notice\n\nYear: 2023")


def test_a_table_with_two_header_rows_names_both():
    rows = [["Room", "Morning"], ["Room", "Seats"], ["A101", "48"]]
    assert texts(Block("table", "", table(rows, 2))) == [
        "Notice\n\nRoom: A101; Morning, Seats: 48."
    ]


def test_text_then_timetables_then_charts_each_with_its_own_labels():
    text = Block("text", "The CSE project is due on 10 January.")
    caption = Block("caption", "Passed in EC")
    pieces = read(CHART, caption, TIMES, text, semester="3")
    timetable = "Timetable and hall ticket"
    assert [(p.page_no, p.scheme, p.semester, p.branch, p.category) for p in pieces] == [
        (4, "2022", "3", None, None),
        (4, "2022", "5", "CS", timetable),
        (4, "2022", "5", "EC", timetable),
        (4, "2022", "3", "EC", None),
    ]


def test_a_few_words_before_the_first_heading_join_its_piece():
    found = texts(Block("text", "Short note."), Block("heading", "Fees"), Block("text", "Pay now."))
    assert found == ["Notice\nFees\n\nShort note.\n\nPay now."]


def test_a_list_with_the_date_first_keeps_every_column():
    rows = [
        ["Date", "Code", "Subject", "Fee"],
        ["12-01-2027", "BXX501", "Kite Theory", "500"],
        ["", "BXX503", "Lamp Systems", ""],
    ]
    (piece,) = read(Block("heading", "Dates"), Block("table", "", table(rows)))
    assert piece.text == (
        "Notice\nDates\n\n"
        "Date: 12-01-2027; Code: BXX501; Subject: Kite Theory; Fee: 500.\n\n"
        "Date: not given; Code: BXX503; Subject: Lamp Systems; Fee: not given."
    )
    assert (piece.scheme, piece.semester, piece.block) == ("2022", "5", 2)


def test_a_grid_without_a_subject_code_becomes_sentences():
    rows = [["Date", "V Semester fee"], ["Date", "Late"], ["12-01-2027", "500"]]
    assert texts(Block("table", "", table(rows, 2))) == [
        "Notice\n\nDate: 12-01-2027; V Semester fee, Late: 500."
    ]


def test_a_blank_value_of_a_chart_is_not_given():
    chart = Block("chart", "", table([["Year", "Passed"], ["2024", ""]]))
    assert texts(chart) == ["Notice\n\nYear: 2024; Passed: not given."]
