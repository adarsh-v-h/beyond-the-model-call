import pytest

from app.documents.pieces import (
    PieceDraft,
    has_blank,
    is_grid,
    row_sentences,
    split_sections,
    suggest_branch,
    table_pieces,
)
from tests.sections import split_text

SPELLINGS = {
    "CS": ["cse", "cs", "computer science", "computer science and engineering"],
    "IS": ["ise", "information science", "information science and engineering"],
    "EC": [
        "ece",
        "ec",
        "electronics and communication",
        "electronics and communication engineering",
    ],
    "EE": ["eee", "ee", "electrical and electronics", "electrical and electronics engineering"],
    "ME": ["mech", "mechanical engineering"],
    "CV": ["civil engineering"],
}


def words(text):
    return len(text.split())


def body(piece):
    return piece.split("\n\n", 1)[1]


def test_split_text_of_nothing_is_empty():
    assert split_text("Exam rules", "  \n\n ", words) == []


def test_split_text_keeps_short_paragraphs_together_under_the_title():
    pieces = split_text(
        "Exam rules", "Phones are not allowed.\r\n\r\nCalculators are\nallowed.", words
    )
    assert pieces == ["Exam rules\n\nPhones are not allowed.\n\nCalculators are allowed."]


def test_split_text_starts_a_piece_at_each_heading_and_repeats_it():
    text = "Exam day\n\nPhones are not allowed.\n\nRevaluation\n\nApply within 7 days."
    assert split_text("Exam rules", text, words) == [
        "Exam rules\nExam day\n\nPhones are not allowed.",
        "Exam rules\nRevaluation\n\nApply within 7 days.",
    ]


def test_a_short_line_ending_with_a_colon_is_not_a_heading():
    pieces = split_text("Notice", "Note:\n\nCarry your ID card.", words)
    assert pieces == ["Notice\n\nNote:\n\nCarry your ID card."]


def test_long_paragraphs_are_cut_at_sentence_ends_under_the_limit():
    sentence = "Students must carry the hall ticket daily."
    text = " ".join([sentence] * 100)
    pieces = split_text("Rules", text, words, max_tokens=301)
    assert len(pieces) == 3
    for piece in pieces:
        assert piece.startswith("Rules\n\n")
        assert len(body(piece).split()) <= 300
        assert body(piece).endswith("daily.")
    assert " ".join(body(p) for p in pieces).split() == text.split()


def test_one_endless_sentence_is_cut_at_word_ends():
    text = " ".join(f"w{i}" for i in range(650))
    pieces = split_text("Rules", text, words, max_tokens=301)
    assert [len(body(p).split()) for p in pieces] == [300, 300, 50]


def test_the_token_limit_can_be_changed_and_counts_the_title():
    pieces = split_text("T", "One two three. Four five six.", words, max_tokens=4)
    assert [body(p) for p in pieces] == ["One two three.", "Four five six."]


ROWS = [
    ["", "B.E. (2025 Scheme)", "B.E. (2022 Scheme)", "B.E. (2022 Scheme)", "B.E. (2022 Scheme)"],
    ["", "III", "V", "VI", "I / II - sem"],
    ["Date, Day", "2.00pm to 5.00pm", "2.00pm to 5.00pm", "9.30am to 12.30pm", "9.30am"],
    ["12-01-2027, Tuesday", "", "B**501", "", "BUHK408"],
    ["19-01-2027, Tuesday", "1B**302", "B **502", "--", ""],
    ["02-02-2027, Tuesday", "", "BRMK557*", "m", ""],
    ["04-02-2027, Thursday", "", "BESK508/ BCS508", "", ""],
    ["03-02-2027, Wednesday", "…", "", "", ""],
]
SCHEMES = ["2022", "2025"]
SUBJECTS = {
    ("2022", "BCS501"): "Software Engineering and Project Management",
    ("2022", "BCS502"): "Computer Networks",
}


def test_table_pieces_make_one_piece_per_branch_for_branch_codes():
    pieces = table_pieces("Timetable", ROWS, 3, ["CS", "EC"], SUBJECTS, SCHEMES, words)
    labels = [(p.scheme, p.semester, p.branch) for p in pieces]
    assert labels == [
        ("2025", "3", "CS"),
        ("2025", "3", "EC"),
        ("2022", "5", "CS"),
        ("2022", "5", "EC"),
        ("2022", None, "all"),
    ]
    assert all(isinstance(p, PieceDraft) for p in pieces)
    assert all(p.page_no == 3 and p.category == "Timetable and hall ticket" for p in pieces)


def test_table_piece_text_names_codes_subjects_and_times():
    pieces = table_pieces("Timetable", ROWS, 3, ["CS", "EC"], SUBJECTS, SCHEMES, words)
    assert pieces[2].text == (
        "Timetable\n"
        "B.E. 2022 scheme, semester 5, CS. Exam time: 2.00pm to 5.00pm.\n"
        "12-01-2027, Tuesday: BCS501 Software Engineering and Project Management\n"
        "19-01-2027, Tuesday: BCS502 Computer Networks\n"
        "02-02-2027, Tuesday: BRMK557\n"
        "04-02-2027, Thursday: BESK508; BCS508"
    )
    assert pieces[1].text == (
        "Timetable\n"
        "B.E. 2025 scheme, semester 3, EC. Exam time: 2.00pm to 5.00pm.\n"
        "19-01-2027, Tuesday: 1BEC302"
    )
    assert pieces[4].text == (
        "Timetable\n"
        "B.E. 2022 scheme, semester unknown, all branches. Exam time: 9.30am.\n"
        "12-01-2027, Tuesday: BUHK408"
    )


LONG_COLUMN = [
    ["", "B.E. (2022 Scheme)"],
    ["", "V"],
    ["Date, Day", "2.00pm to 5.00pm"],
    *([f"{day:02d}-01-2027, Monday", f"B**5{day:02d}"] for day in range(1, 31)),
]


def test_no_piece_is_over_the_token_limit_and_every_exam_date_is_kept_once():
    sentences = [f"Counter {number} opens late." for number in range(40)]
    text = "\n\n".join(["Late fee", " ".join(sentences), "x " * 150])
    from_text = split_text("Rules", text, len, max_tokens=200)
    from_sections = split_sections("Rules", [("Late fee", sentences)], len, max_tokens=200)
    pieces = table_pieces(
        "Timetable", LONG_COLUMN, 1, ["CS", "EC"], {}, SCHEMES, len, max_tokens=200
    )
    timetable = [piece.text for piece in pieces]
    assert max(len(piece) for piece in from_text + from_sections + timetable) <= 200
    for sentence in sentences:
        assert sum(sentence in piece for piece in from_text) == 1
        assert sum(sentence in piece for piece in from_sections) == 1
    for branch in ("CS", "EC"):
        top = f"Timetable\nB.E. 2022 scheme, semester 5, {branch}. Exam time: 2.00pm to 5.00pm.\n"
        lines = []
        for piece in pieces:
            if piece.branch == branch:
                assert piece.text.startswith(top)
                lines += piece.text.removeprefix(top).split("\n")
        assert lines == [f"{day:02d}-01-2027, Monday: B{branch}5{day:02d}" for day in range(1, 31)]


def test_a_timetable_column_over_the_token_limit_gives_two_pieces_with_the_same_labels():
    pieces = table_pieces("Timetable", LONG_COLUMN, 1, ["CS"], {}, SCHEMES, len, max_tokens=500)
    assert [(p.scheme, p.semester, p.branch) for p in pieces] == [("2022", "5", "CS")] * 2


def test_table_without_date_rows_gives_nothing():
    assert table_pieces("T", [["a", "b"], ["c", "d"]], 1, ["CS"], {}, SCHEMES, words) == []


def test_a_column_header_without_a_scheme_is_unknown():
    rows = [["", "III"], ["Date", "9.30am"], ["04-01-2027, Monday", "BCS301"]]
    (piece,) = table_pieces("T", rows, 1, ["CS"], {}, SCHEMES, words)
    assert (piece.scheme, piece.semester, piece.branch) == (None, "3", "all")
    assert "B.E. unknown scheme, semester 3, all branches." in piece.text


def test_table_schemes_come_from_the_given_list():
    rows = [["", "B.E. (2031 Scheme)"], ["", "III"], ["Date", "9.30am"], ["04-01-2027", "BCS301"]]
    (known,) = table_pieces("T", rows, 1, ["CS"], {("2031", "BCS301"): "Maths"}, ["2031"], words)
    assert known.scheme == "2031"
    assert known.text.endswith("04-01-2027: BCS301 Maths")
    (unknown,) = table_pieces("T", rows, 1, ["CS"], {("2031", "BCS301"): "Maths"}, ["2022"], words)
    assert unknown.scheme is None
    assert unknown.text.endswith("04-01-2027: BCS301")


def test_a_subject_name_is_taken_from_the_scheme_of_the_column():
    rows = [
        ["", "2022 Scheme", "2025 Scheme"],
        ["", "III", "III"],
        ["Date", "9.30am", "9.30am"],
        ["04-01-2027", "BCS301", "BCS301"],
    ]
    names = {("2022", "BCS301"): "Old maths", ("2025", "BCS301"): "New maths"}
    old, new = table_pieces("T", rows, 1, ["CS"], names, SCHEMES, words)
    assert old.text.endswith("BCS301 Old maths")
    assert new.text.endswith("BCS301 New maths")


@pytest.mark.parametrize(
    ("text", "branch"),
    [
        ("Dept. of CSE: project submission by 10 January.", "CS"),
        ("This is for Computer Science students.", "CS"),
        ("Mechanical Engineering lab exams start on Monday.", "ME"),
        ("Students of ECE must report at 9 am.", "EC"),
        ("CSE and ECE students must report at 9 am.", None),
        ("All students must carry the ID card.", None),
        ("Tell me if this is late.", None),
    ],
)
def test_suggest_branch(text, branch):
    assert suggest_branch(text, SPELLINGS) == branch


def test_ordinary_words_never_suggest_a_branch_with_the_seeded_spellings(conn):
    spellings = dict(conn.execute("select code, spellings from branches").fetchall())
    expected = {
        "NOTICE\nTHE LAST DATE FOR EXAM FEE IS 10 JUNE 2026": None,
        "PLACEMENT DRIVE: BRING YOUR CV AND HALL TICKET": None,
        "THE LAST DATE FOR EXAM FEE IS 10 JUNE 2026. Pay online.": None,
        "Bring your CV and hall ticket.": None,
        "Mechanical pencils and geometry boxes are allowed in the hall.": None,
        "Wear civil dress. Phones are not allowed.": None,
        "CALL ME AT THE EXAM SECTION": None,
        "Dept. of ISE": "IS",
        "Mechanical Engineering lab exams start on Monday.": "ME",
        "Civil Engineering students": "CV",
    }
    assert {text: suggest_branch(text, spellings) for text in expected} == expected


PDF_TEXT = "\r\n".join(
    [
        "Sample document, made up for a college project demo.",
        "Rules for the examination hall",
        "Ref: EXAM/2026/004",
        "These rules apply to every theory examination in the December session. Students must",
        "read them before the first paper.",
        "Reporting time",
        "Students must report at the exam hall 20 minutes before the start time.",
        "Identity cards",
        "A student who forgets the college ID card may write the paper with the hall ticket",
        "and another photo ID.",
    ]
)


def test_pdf_text_without_blank_lines_is_cut_at_short_heading_lines():
    assert split_text("Exam hall rules", PDF_TEXT, words) == [
        "Exam hall rules\nRules for the examination hall\n\n"
        "Sample document, made up for a college project demo.\n\n"
        "Ref: EXAM/2026/004 These rules apply"
        " to every theory examination in the December session. Students must read them"
        " before the first paper.",
        "Exam hall rules\nReporting time\n\nStudents must report at the exam hall 20 minutes"
        " before the start time.",
        "Exam hall rules\nIdentity cards\n\nA student who forgets the college ID card may write"
        " the paper with the hall ticket and another photo ID.",
    ]


def test_a_short_line_after_an_unfinished_sentence_is_not_a_heading():
    text = "Show the hall ticket together with\nthe ID card\nat the door of the hall."
    assert split_text("Notice", text, words) == [
        "Notice\n\nShow the hall ticket together with the ID card at the door of the hall."
    ]


def test_a_short_last_line_is_not_a_heading():
    text = "Bring these to every paper.\nHall ticket"
    assert split_text("Notice", text, words) == [
        "Notice\n\nBring these to every paper. Hall ticket"
    ]


def test_a_short_line_ending_with_punctuation_is_not_a_heading():
    for line in [
        "Note:",
        "For example,",
        "Is this allowed?",
        "Done!",
        "Keep it short;",
        "Read it twice.",
    ]:
        text = f"Bring the hall ticket.\n{line}\nThe exam section checks it at the door."
        assert split_text("Notice", text, words) == ["Notice\n\n" + text.replace("\n", " ")], line


def test_a_line_of_nine_words_is_not_a_heading():
    text = (
        "Bring the hall ticket.\nThis line has exactly nine words in it today\n"
        "The exam section checks it at the door."
    )
    assert split_text("Notice", text, words) == ["Notice\n\n" + text.replace("\n", " ")]


def test_a_line_of_eight_words_after_a_question_mark_is_a_heading():
    text = (
        "Who may write?\nThis line has exactly eight words in it\n"
        "All registered students may write."
    )
    assert split_text("Notice", text, words) == [
        "Notice\nThis line has exactly eight words in it\n\nWho may write?\n\n"
        "All registered students may write.",
    ]


def test_a_line_after_an_exclamation_is_a_heading():
    text = "Stop writing!\nAfter the bell\nHand in the paper."
    assert split_text("Notice", text, words) == [
        "Notice\nAfter the bell\n\nStop writing!\n\nHand in the paper.",
    ]


def test_a_following_line_must_be_in_the_same_paragraph():
    text = "Bring these to every paper.\nHall ticket\n\nPhones stay outside."
    assert split_text("Notice", text, words) == [
        "Notice\n\nBring these to every paper. Hall ticket\n\nPhones stay outside."
    ]


def test_a_long_section_under_a_line_heading_is_cut_and_repeats_the_heading():
    text = "Read this first.\nLate entry\nOne two three. Four five six. Seven eight nine."
    pieces = split_text("T", text, words, max_tokens=6)
    assert pieces == [
        "T\nLate entry\n\nRead this first.",
        "T\nLate entry\n\nOne two three.",
        "T\nLate entry\n\nFour five six.",
        "T\nLate entry\n\nSeven eight nine.",
    ]


@pytest.mark.parametrize(
    "line",
    [
        "Is this allowed?",
        "Done!",
        "Keep it short;",
        "for students",
        "For example,",
        "This line has exactly nine words in it today",
    ],
)
def test_a_line_alone_without_the_heading_shape_is_not_a_heading(line):
    text = f"Bring the hall ticket.\n\n{line}\n\nThe exam section checks it at the door."
    assert split_text("Notice", text, words) == [f"Notice\n\n{text}"]


def test_the_first_line_of_a_page_can_be_a_heading():
    text = "Reporting time\nStudents must report at the hall\n20 minutes before the start time."
    assert split_text("Notice", text, words) == [
        "Notice\nReporting time\n\n"
        "Students must report at the hall 20 minutes before the start time."
    ]


def test_the_first_line_of_a_later_paragraph_can_be_a_heading():
    text = "Late fee\nThe fee is Rs 500.\n\nHall ticket\nCarry it to every paper."
    assert split_text("Notice", text, words) == [
        "Notice\nLate fee\n\nThe fee is Rs 500.",
        "Notice\nHall ticket\n\nCarry it to every paper.",
    ]


def test_a_first_line_that_runs_on_is_not_a_heading():
    text = "Students must carry the hall ticket\nand the ID card to every paper."
    assert split_text("Notice", text, words) == [
        "Notice\n\nStudents must carry the hall ticket and the ID card to every paper."
    ]


def test_a_line_after_a_sentence_that_runs_on_is_not_a_heading():
    text = "Phones stay outside.\nStudents must carry the hall ticket\nand the ID card."
    assert split_text("Notice", text, words) == [
        "Notice\n\nPhones stay outside. Students must carry the hall ticket and the ID card."
    ]


def test_a_line_in_lower_case_after_a_sentence_is_not_a_heading():
    text = "Phones stay outside.\nthe ID card\nCarry it to every paper."
    assert split_text("Notice", text, words) == [
        "Notice\n\nPhones stay outside. the ID card Carry it to every paper."
    ]


@pytest.mark.parametrize("bullet", ["•", "●", "▪", "◦", "-", "–", "*"])
def test_a_list_item_is_not_a_heading(bullet):
    items = f"{bullet} Unpaid dues\n{bullet} An open case"
    text = f"Withheld results\nIt is withheld for a reason.\n{items}"
    assert split_text("Notice", text, words) == [
        "Notice\nWithheld results\n\n"
        f"It is withheld for a reason. {bullet} Unpaid dues {bullet} An open case"
    ]


def test_a_heading_and_the_line_after_it_may_start_with_a_digit():
    text = "Pay the fee first.\n2022 scheme students\n5 January is the last date."
    assert split_text("Notice", text, words) == [
        "Notice\n2022 scheme students\n\nPay the fee first.\n\n5 January is the last date."
    ]


def test_long_text_is_also_cut_after_a_question_mark_and_an_exclamation():
    text = "One two? Three four five! Six seven."
    assert split_text("T", text, words, max_tokens=4) == [
        "T\n\nOne two?",
        "T\n\nThree four five!",
        "T\n\nSix seven.",
    ]


def test_short_leading_paragraphs_each_stay_a_paragraph():
    text = "First note.\n\nSecond note.\n\nLate fee\n\nPay Rs 500."
    assert split_text("Notice", text, words) == [
        "Notice\nLate fee\n\nFirst note.\n\nSecond note.\n\nPay Rs 500."
    ]


def test_leading_text_under_twenty_words_joins_the_first_section_only():
    intro = " ".join(["word"] * 18) + " end."
    text = f"{intro}\n\nLate fee\n\nPay Rs 500.\n\nHall ticket\n\nCarry it."
    assert split_text("Notice", text, words) == [
        f"Notice\nLate fee\n\n{intro}\n\nPay Rs 500.",
        "Notice\nHall ticket\n\nCarry it.",
    ]


def test_leading_text_of_twenty_words_stays_a_piece():
    intro = " ".join(["word"] * 19) + " end."
    assert split_text("Notice", f"{intro}\n\nLate fee\n\nPay Rs 500.", words) == [
        f"Notice\n\n{intro}",
        "Notice\nLate fee\n\nPay Rs 500.",
    ]


def test_short_leading_paragraphs_are_counted_together():
    first, second = " ".join(["word"] * 11) + " end.", " ".join(["more"] * 11) + " end."
    assert split_text("Notice", f"{first}\n\n{second}\n\nLate fee\n\nPay Rs 500.", words) == [
        f"Notice\n\n{first}\n\n{second}",
        "Notice\nLate fee\n\nPay Rs 500.",
    ]


GRID = [
    ["Date, Day", "2022 Scheme", "2022 Scheme"],
    ["Date, Day", "III Semester", "V Semester"],
    ["Date, Day", "9.30 am to 12.30 pm", "2.00 pm to 5.00 pm"],
    ["12-01-2027", "BXX301", "BXX501"],
    ["", "BXX302", ""],
    ["15-01-2027", "", "BXX503"],
]


def test_a_grid_has_dates_first_and_a_scheme_or_semester_above_a_column():
    assert is_grid(GRID, SCHEMES)
    times = ["Date", "2.00 pm"]
    dates = ["12-01-2027", "BXX501"]
    assert is_grid([["Date", "V Semester"], times, dates], SCHEMES)
    assert is_grid([["Date", "2022 Scheme"], times, dates], SCHEMES)
    assert is_grid([["Date", "Exam"], ["Date", "V Semester"], times, dates], SCHEMES)
    assert is_grid([["", "V Semester"], ["", "2.00 pm"], dates], SCHEMES)


@pytest.mark.parametrize(
    "rows",
    [
        [["Date", "Code"], ["12-01-2027", "BXX501"]],
        [["Date", "V Semester"], ["12-01-2027", "BXX501"]],
        [["Date", "2022 Scheme"], ["12-01-2027", "BXX501"]],
        [["Code", "V Semester"], ["Code", "2.00 pm"], ["BXX501", "12-01-2027"]],
        [["V Semester", "Code"], ["Date", "2.00 pm"], ["12-01-2027", "BXX501"]],
        [["Date", "Code"], ["Date", "2.00 pm"], ["12-01-2027", "V Semester"]],
        [["Date", "III and V Semester"], ["Date", "2.00 pm"], ["12-01-2027", "BXX501"]],
        [["Date", "III Sem"], ["Date", "V Sem"], ["Date", "2.00 pm"], ["12-01-2027", "BXX501"]],
        [["Date", "2019 Scheme"], ["Date", "2.00 pm"], ["12-01-2027", "BXX501"]],
        [["V Semester fees"] * 3, ["Date", "Code", "Fee"], ["12-01-2027", "BXX501", "500"]],
        [["12-01-2027", "V Semester"]],
        [["Date", "V Semester"]],
        [],
    ],
)
def test_a_list_is_no_grid(rows):
    assert not is_grid(rows, SCHEMES)


@pytest.mark.parametrize("empty", ["", "  "])
def test_an_empty_date_of_a_grid_is_not_given_and_other_empty_cells_stay_out(empty):
    rows = [*GRID[:4], [empty, "BXX302", empty], GRID[5]]
    third, fifth = table_pieces("T", rows, 1, ["CS"], {}, SCHEMES, words)
    time = "Time: 9.30 am to 12.30 pm"
    assert third.text.splitlines()[1:] == [
        "B.E. 2022 scheme, semester 3, all branches. Exam time: 9.30 am to 12.30 pm.",
        f"Date: 12-01-2027; {time}; Exam: BXX301",
        f"Date: not given; {time}; Exam: BXX302",
    ]
    assert fifth.text.splitlines()[2:] == ["12-01-2027: BXX501", "15-01-2027: BXX503"]


def test_a_grid_line_with_a_blank_names_every_exam_and_a_blank_time():
    rows = [*GRID[:2], ["Date, Day", "", "2.00 pm"], ["", "BXX301/BXX302", ""], *GRID[5:]]
    names = {("2022", "BXX301"): "Bridge Design"}
    third, fifth = table_pieces("T", rows, 1, ["CS"], names, SCHEMES, words)
    line = "Date: not given; Time: not given; Exam: BXX301 Bridge Design, BXX302"
    assert third.text.splitlines()[2:] == [line]
    assert fifth.text.splitlines()[2:] == ["15-01-2027: BXX503"]
    assert has_blank(third.text)
    assert not has_blank(fifth.text)


@pytest.mark.parametrize(
    ("first", "third_line", "fifth_line"),
    [
        (
            "",
            "Date: not given; Time: 9.30 am to 12.30 pm; Exam: BXX301",
            "Date: not given; Time: 2.00 pm to 5.00 pm; Exam: BXX501",
        ),
        (
            "12 Jan 2027",
            "Date: 12 Jan 2027; Time: 9.30 am to 12.30 pm; Exam: BXX301",
            "12 Jan 2027: BXX501",
        ),
    ],
)
def test_a_row_of_codes_above_the_first_date_is_no_time_row(first, third_line, fifth_line):
    rows = [*GRID[:3], [first, "BXX301", "BXX501"], *GRID[4:]]
    assert is_grid(rows, SCHEMES)
    third, fifth = table_pieces("T", rows, 1, ["CS"], {}, SCHEMES, words)
    assert third.text.splitlines()[1:] == [
        "B.E. 2022 scheme, semester 3, all branches. Exam time: 9.30 am to 12.30 pm.",
        third_line,
        "Date: not given; Time: 9.30 am to 12.30 pm; Exam: BXX302",
    ]
    last = (
        "15-01-2027: BXX503"
        if first
        else ("Date: 15-01-2027; Time: 2.00 pm to 5.00 pm; Exam: BXX503")
    )
    assert fifth.text.splitlines()[2:] == [fifth_line, last]


def test_two_rows_of_codes_above_the_first_date_are_both_kept():
    rows = [*GRID[:3], ["", "1BXPA103", ""], ["", "B**302*", ""], *GRID[3:]]
    third = table_pieces("T", rows, 1, ["CS"], {}, SCHEMES, words)[0]
    assert third.text.splitlines()[2:4] == [
        "Date: not given; Time: 9.30 am to 12.30 pm; Exam: 1BXPA103",
        "Date: not given; Time: 9.30 am to 12.30 pm; Exam: BCS302",
    ]


@pytest.mark.parametrize(
    "text",
    [
        "Notice\n\nDate: not given; Code: BXX503.",
        "Notice\n\nCode: BXX503; Date: not given.",
        "Notice\n\nCode: BXX503; Date: not given",
        "Notice\nB.E. 2022 scheme.\nDate: not given; Time: 2.00 pm; Exam: BXX502",
        row_sentences([["Date", "Code"], ["", "BXX503"]], 1)[0],
    ],
)
def test_a_blank_is_found_in_a_piece(text):
    assert has_blank(text)


@pytest.mark.parametrize(
    "text",
    [
        "Hall tickets are not given on Sunday.",
        "Note: not given on Sunday.",
        "A mark that is not given: ask the office.",
        "Late forms are not given.",
        "not given: BXX502",
        "Date: 12-01-2027; Code: BXX503.",
        "Date: Not given; Code: BXX503.",
        "",
    ],
)
def test_normal_prose_holds_no_blank(text):
    assert not has_blank(text)
