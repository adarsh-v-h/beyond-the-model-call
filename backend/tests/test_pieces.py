import pytest

from app.documents.pieces import PieceDraft, split_text, suggest_branch, table_pieces

SPELLINGS = {
    "CS": ["cse", "cs", "computer science", "computer science and engineering"],
    "IS": ["ise", "is", "information science", "information science and engineering"],
    "EC": [
        "ece",
        "ec",
        "electronics and communication",
        "electronics and communication engineering",
    ],
    "EE": ["eee", "ee", "electrical and electronics", "electrical and electronics engineering"],
    "ME": ["mech", "me", "mechanical", "mechanical engineering"],
    "CV": ["civil", "cv", "civil engineering"],
}


def body(piece):
    return piece.split("\n\n", 1)[1]


def test_split_text_of_nothing_is_empty():
    assert split_text("Exam rules", "  \n\n ") == []


def test_split_text_keeps_short_paragraphs_together_under_the_title():
    pieces = split_text("Exam rules", "Phones are not allowed.\r\n\r\nCalculators are\nallowed.")
    assert pieces == ["Exam rules\n\nPhones are not allowed.\n\nCalculators are allowed."]


def test_split_text_starts_a_piece_at_each_heading_and_repeats_it():
    text = "Exam day\n\nPhones are not allowed.\n\nRevaluation\n\nApply within 7 days."
    assert split_text("Exam rules", text) == [
        "Exam rules\nExam day\n\nPhones are not allowed.",
        "Exam rules\nRevaluation\n\nApply within 7 days.",
    ]


def test_a_short_line_ending_with_a_colon_is_not_a_heading():
    pieces = split_text("Notice", "Note:\n\nCarry your ID card.")
    assert pieces == ["Notice\n\nNote:\n\nCarry your ID card."]


def test_long_paragraphs_are_cut_at_sentence_ends_under_the_limit():
    sentence = "Students must carry the hall ticket daily."
    text = " ".join([sentence] * 100)
    pieces = split_text("Rules", text)
    assert len(pieces) == 3
    for piece in pieces:
        assert piece.startswith("Rules\n\n")
        assert len(body(piece).split()) <= 300
        assert body(piece).endswith("daily.")
    assert " ".join(body(p) for p in pieces).split() == text.split()


def test_one_endless_sentence_is_cut_by_word_count():
    text = " ".join(f"w{i}" for i in range(650))
    pieces = split_text("Rules", text)
    assert [len(body(p).split()) for p in pieces] == [300, 300, 50]


def test_max_words_can_be_changed():
    pieces = split_text("T", "One two three. Four five six.", max_words=3)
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
    pieces = table_pieces("Timetable", ROWS, 3, ["CS", "EC"], SUBJECTS, SCHEMES)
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
    pieces = table_pieces("Timetable", ROWS, 3, ["CS", "EC"], SUBJECTS, SCHEMES)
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


def test_table_without_date_rows_gives_nothing():
    assert table_pieces("T", [["a", "b"], ["c", "d"]], 1, ["CS"], {}, SCHEMES) == []


def test_a_column_header_without_a_scheme_is_unknown():
    rows = [["", "III"], ["Date", "9.30am"], ["04-01-2027, Monday", "BCS301"]]
    (piece,) = table_pieces("T", rows, 1, ["CS"], {}, SCHEMES)
    assert (piece.scheme, piece.semester, piece.branch) == (None, "3", "all")
    assert "B.E. unknown scheme, semester 3, all branches." in piece.text


def test_table_schemes_come_from_the_given_list():
    rows = [["", "B.E. (2031 Scheme)"], ["", "III"], ["Date", "9.30am"], ["04-01-2027", "BCS301"]]
    (known,) = table_pieces("T", rows, 1, ["CS"], {("2031", "BCS301"): "Maths"}, ["2031"])
    assert known.scheme == "2031"
    assert known.text.endswith("04-01-2027: BCS301 Maths")
    (unknown,) = table_pieces("T", rows, 1, ["CS"], {("2031", "BCS301"): "Maths"}, ["2022"])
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
    old, new = table_pieces("T", rows, 1, ["CS"], names, SCHEMES)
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
