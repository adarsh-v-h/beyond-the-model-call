import csv
import re
from datetime import date
from pathlib import Path

import pytest

from app.adapters.pdf_reader import PdfiumReader
from app.audience import ALL
from app.config import load_config
from app.documents.pieces import split_text
from app.parts import build_parts
from scripts.demo.documents import SAMPLE_LINE, DemoDocument, read_all, to_pdf

PROJECT = Path(__file__).resolve().parents[2]
DOCUMENTS = PROJECT / "data" / "demo" / "documents"
EVAL = PROJECT / "eval"
FORBIDDEN = re.compile(
    r"vtu|visvesvaraya|university|https?:|www\.|@|\b\d{10}\b|\+91|letterhead", re.IGNORECASE
)
TIMETABLE_CODE = re.compile(r"^B[A-Z]{2,3}\d{3}[A-Z]?$")
LABELS = {
    1: ("all", "all", "all"),
    2: ("all", "all", "all"),
    3: ("all", "all", "all"),
    4: ("2022", "all", "all"),
    5: ("all", "all", "all"),
    6: ("2022", "all", "all"),
    7: ("all", "all", "all"),
    8: ("all", "all", "all"),
    9: ("2022", "all", "all"),
    10: ("all", "all", "all"),
    11: ("2022", "5", "CS"),
    12: ("all", "all", "all"),
}


def documents() -> list[DemoDocument]:
    return read_all(DOCUMENTS)


def branch_codes(conn) -> set[str]:
    return {code for (code,) in conn.execute("select code from branches").fetchall()}


def rows(name: str) -> list[dict[str, str]]:
    with (EVAL / name).open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def all_text() -> str:
    return " ".join(document.body for document in documents()).lower()


def test_twelve_numbered_documents():
    names = [document.path.name for document in documents()]
    assert len(names) == 12
    assert [name[:3] for name in names] == [f"{n:02d}-" for n in range(1, 13)]


@pytest.mark.parametrize("index", range(12))
def test_each_document_is_a_marked_sample_with_valid_labels(conn, index):
    document = documents()[index]
    name, body = document.path.name, document.body
    config = load_config()
    assert 1 <= len(document.title) <= 80
    assert date(2026, 10, 1) <= document.issued_on <= date(2026, 12, 15)
    assert document.scheme in {ALL, *config.schemes}
    assert document.semester in {ALL, *map(str, config.semesters)}
    assert document.branch in {ALL} | branch_codes(conn)
    lines = body.splitlines()
    assert lines[0] == SAMPLE_LINE
    assert f"# {document.title}" in lines
    assert 150 <= len(body.split()) <= 450, name
    forbidden = FORBIDDEN.search(f"{body} {document.title}")
    assert not forbidden, forbidden.group(0)
    assert "|" not in body and "](" not in body and "![" not in body
    assert not re.search(r"\*|(^|\s)_\w|\w_(\s|$)", body), name
    assert re.search(r"^Ref: \S+", body, re.MULTILINE), name
    assert (document.scheme, document.semester, document.branch) == LABELS[index + 1]


def test_the_branch_notice_and_the_revision():
    docs = documents()
    cs, revised = docs[10], docs[11]
    assert (cs.scheme, cs.semester, cs.branch) == ("2022", "5", "CS")
    assert revised.replaces == docs[0].title
    assert "rs 750" in revised.body.lower()
    assert "rs 500" in docs[0].body.lower()
    assert all(document.replaces is None for document in docs[:11])


def valid_profile(row: dict[str, str], branches: set[str]) -> bool:
    config = load_config()
    return (
        row["scheme"] in config.schemes
        and row["semester"] in set(map(str, config.semesters))
        and row["branch"] in branches
    )


def subject_codes() -> set[str]:
    with (PROJECT / "data" / "subjects.csv").open(encoding="utf-8", newline="") as file:
        return {row["code"] for row in csv.DictReader(file) if row["scheme"] == "2022"}


def phrase_ok(phrase: str) -> bool:
    return 3 <= len(phrase.split()) <= 8 and "#" not in phrase and not phrase.startswith("-")


def test_retrieval_set(conn):
    branches = branch_codes(conn)
    data = rows("retrieval.csv")
    assert list(data[0]) == ["question", "scheme", "semester", "branch", "expected"]
    assert len(data) == 60
    assert all(valid_profile(row, branches) and row["question"].strip() for row in data)
    off = [row for row in data if not row["expected"]]
    assert len(off) == 10
    text = all_text()
    codes = [row for row in data if TIMETABLE_CODE.match(row["expected"])]
    assert 5 <= len(codes) <= 10
    assert all((r["scheme"], r["semester"], r["branch"]) == ("2022", "5", "CS") for r in codes)
    assert {row["expected"] for row in codes} <= subject_codes()
    phrases = [row for row in data if row["expected"] and row not in codes]
    assert len(phrases) >= 40
    assert len({row["question"].lower() for row in data}) == len(data)
    for row in phrases:
        assert phrase_ok(row["expected"]), row
        assert row["expected"].lower() in text, row


def test_audience_set():
    data = rows("audience.csv")
    assert list(data[0]) == ["question", "scheme", "semester", "branch", "expected"]
    assert len(data) == 10
    assert all(phrase_ok(row["expected"]) for row in data)
    cs = [row for row in data if row["branch"] == "CS"]
    ec = [row for row in data if row["branch"] == "EC"]
    assert len(cs) == len(ec) == 5
    assert [row["question"] for row in cs] == [row["question"] for row in ec]
    docs = documents()
    assert all((r["scheme"], r["semester"]) == ("2022", "5") for r in data)
    assert all(r["expected"].lower() in docs[10].body.lower() for r in cs)
    common = " ".join(document.body for document in docs[:3]).lower()
    assert all(r["expected"].lower() in common for r in ec)
    assert all(r["expected"].lower() not in common for r in cs)
    assert all(r["expected"].lower() not in docs[10].body.lower() for r in ec)


def test_answers_set(conn):
    branches = branch_codes(conn)
    data = rows("answers.csv")
    assert list(data[0]) == ["question", "scheme", "semester", "branch", "expect"]
    assert len(data) == 40
    assert all(valid_profile(row, branches) and row["expect"].strip() for row in data)
    assert sum(row["expect"] == "NOT_FOUND" for row in data) == 10
    assert len({row["question"].lower() for row in data}) == 40
    assert len({row["expect"].lower() for row in data if row["expect"] != "NOT_FOUND"}) >= 20
    text = all_text()
    assert all(r["expect"].lower() in text for r in data if r["expect"] != "NOT_FOUND")


@pytest.mark.model
def test_every_cs_question_reaches_the_cs_notice_at_the_similar_question_cut_off(settings):
    notice = next(d for d in documents() if d.branch == "CS" and "practical" in d.title)
    pages = PdfiumReader().pages(to_pdf(notice))
    embedder = build_parts(settings, fake=False).embedder
    texts = [
        text
        for page in pages
        for text in split_text(notice.title, page.text, embedder.count_tokens)
    ]
    pieces = embedder.embed_passages(texts)
    with (EVAL / "audience.csv").open(encoding="utf-8", newline="") as file:
        questions = [row["question"] for row in csv.DictReader(file) if row["branch"] == "CS"]
    assert len(questions) == 5
    best = {q: max(float(embedder.embed_query(q) @ piece) for piece in pieces) for q in questions}
    cut_off = load_config().similar_question_min
    assert {q: round(score, 3) for q, score in best.items() if score < cut_off} == {}
