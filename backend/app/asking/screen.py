import re
from dataclasses import dataclass

from app.asking.clean import clean

MAX_LENGTH = 500
GREETINGS = frozenset(
    {
        "hi",
        "hello",
        "hey",
        "thanks",
        "thank you",
        "thank you so much",
        "ok",
        "okay",
        "good morning",
        "good evening",
        "bye",
    }
)
WORDS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth")
ROMAN = ("i", "ii", "iii", "iv", "v", "vi", "vii", "viii")
SEMESTER_FORMS = (
    re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s*sem(?:ester)?\b"),
    re.compile(r"\bsem(?:ester)?\s*(\d{1,2})\b"),
    re.compile(rf"\b({'|'.join(WORDS)})\s+sem(?:ester)?\b"),
    re.compile(rf"\b({'|'.join(ROMAN)})\s+sem(?:ester)?\b"),
)
YEAR_FORM = re.compile(r"\b([1-4])(?:st|nd|rd|th)\s+year\b")


@dataclass(frozen=True)
class Screen:
    kind: str
    message: str


def _number(value: str) -> int:
    if value.isdigit():
        return int(value)
    return (WORDS.index(value) if value in WORDS else ROMAN.index(value)) + 1


def _named_semester(question: str, semester: int) -> str | None:
    text = question.lower()
    for form in SEMESTER_FORMS:
        for match in form.finditer(text):
            if _number(match.group(1)) != semester:
                return str(_number(match.group(1)))
    for match in YEAR_FORM.finditer(text):
        year = int(match.group(1))
        if semester not in (2 * year - 1, 2 * year):
            return f"{2 * year - 1} or {2 * year}"
    return None


def _two_questions(question: str) -> bool:
    between = question[question.find("?") : question.rfind("?")]
    return any(char.isalnum() for char in between)


def screen(question: str, semester: int) -> Screen | None:
    if not any(char.isalnum() for char in question):
        return Screen("empty", "Please type a question.")
    if len(question) > MAX_LENGTH:
        return Screen("too_long", f"Please shorten your question to under {MAX_LENGTH} characters.")
    cleaned = clean(question)
    if cleaned in GREETINGS:
        return Screen(
            "greeting",
            "Hello. Ask me anything about your exams, for example: When is my first exam?",
        )
    if _two_questions(question):
        return Screen("two_questions", "Please ask one question at a time.")
    named = _named_semester(question, semester)
    if named is not None:
        return Screen(
            "semester_mismatch",
            f"Your profile says semester {semester}, but the question is about semester "
            f"{named}. Please change the profile or the question.",
        )
    if len(cleaned.split()) < 3:
        return Screen(
            "vague",
            "Please ask a full question, for example: What is the last date for revaluation?",
        )
    return None
