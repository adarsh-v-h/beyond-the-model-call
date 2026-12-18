import pytest

from app.asking.clean import clean
from app.asking.screen import MAX_LENGTH, Screen, screen


@pytest.mark.parametrize(
    ("raw", "cleaned"),
    [
        ("  When is the  REVAL fee?? ", "when is the revaluation fee"),
        ("Hall tkt lost!", "hall ticket lost"),
        ("I am NOT eligible.", "i am not eligible"),
        ("Ｆｅｅ for sem 5", "fee for semester 5"),
        ("seminar hall", "seminar hall"),
        ("CIE and IA marks", "continuous internal evaluation and internal assessment marks"),
    ],
)
def test_clean(raw, cleaned):
    assert clean(raw) == cleaned


def kind(question, semester=5):
    result = screen(question, semester)
    return None if result is None else result.kind


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("   ", "empty"),
        ("?? !!", "empty"),
        ("x" * 501, "too_long"),
        ("Hi", "greeting"),
        ("thank you!", "greeting"),
        ("When is the exam? Where is the hall?", "two_questions"),
        ("When is the exam?? Where is the hall??", "two_questions"),
        ("When is my first exam??", None),
        ("When is my first exam? ?!?", None),
        ("When is the 3rd sem exam", "semester_mismatch"),
        ("sem 3 timetable please", "semester_mismatch"),
        ("third semester revaluation fee", "semester_mismatch"),
        ("III sem results date", "semester_mismatch"),
        ("1st year exam dates", "semester_mismatch"),
        ("last date?", "vague"),
        ("fee", "vague"),
        ("What is the late fee?", None),
        ("exam fee and last date?", None),
        ("When is the 5th sem exam?", None),
        ("3rd year exam dates please", None),
        ("Is the exam on 3 Jan?", None),
    ],
)
def test_screen_kinds(question, expected):
    assert kind(question) == expected


def test_screen_messages():
    assert screen("", 5) == Screen("empty", "Type a question.")
    assert screen("When is the 3rd sem exam", 5).message == (
        "Your profile says semester 5, but the question is about semester 3. "
        "Change the profile or the question."
    )
    assert screen("1st year exam dates", 5).message == (
        "Your profile says semester 5, but the question is about semester 1 or 2. "
        "Change the profile or the question."
    )
    assert screen("ok", 5).message.startswith("Hello.")
    assert screen("x" * 501, 5).message == "Shorten your question to under 500 characters."
    assert screen("When is the exam? Where is the hall?", 5).message == (
        "Ask one question at a time."
    )
    assert screen("fee", 5).message == (
        "Ask a full question, for example: What is the last date for revaluation?"
    )
    for question in ["", "x" * 501, "When is the exam? Where is the hall?", "fee", "3rd sem exam"]:
        assert "please" not in screen(question, 5).message.lower()


def test_the_length_message_names_the_limit():
    assert screen("x" * MAX_LENGTH, 5).kind != "too_long"
    assert f"{MAX_LENGTH} characters" in screen("x" * (MAX_LENGTH + 1), 5).message


def test_a_long_greeting_is_checked_for_length_first():
    assert kind("hi" + " " * 600) == "too_long"
