import csv
import re
from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parents[2]
DOCUMENTS = PROJECT / "data" / "demo" / "documents"
EVAL = PROJECT / "eval"
SAMPLE_LINE = "Sample document, made up for a college project demo."
KEYS = ("title", "issued_on", "scheme", "semester", "branch")
BRANCHES = {"CS", "IS", "EC", "EE", "ME", "CV"}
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


def parse(path: Path) -> tuple[dict[str, str], str]:
    text = path.read_text(encoding="utf-8")
    _, front, body = text.split("---\n", 2)
    fields = dict(line.split(": ", 1) for line in front.strip().splitlines())
    return fields, body


def documents() -> list[tuple[Path, dict[str, str], str]]:
    return [(path, *parse(path)) for path in sorted(DOCUMENTS.glob("*.md"))]


def rows(name: str) -> list[dict[str, str]]:
    with (EVAL / name).open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def all_text() -> str:
    return " ".join(body for _, _, body in documents()).lower()


def test_twelve_numbered_documents():
    names = [path.name for path, _, _ in documents()]
    assert len(names) == 12
    assert [name[:3] for name in names] == [f"{n:02d}-" for n in range(1, 13)]


@pytest.mark.parametrize("index", range(12))
def test_each_document_is_a_marked_sample_with_valid_labels(index):
    path, fields, body = documents()[index]
    assert set(KEYS) <= set(fields) <= set(KEYS) | {"replaces"}, path.name
    assert 1 <= len(fields["title"]) <= 80
    assert "2026-10-01" <= fields["issued_on"] <= "2026-12-15"
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", fields["issued_on"])
    assert fields["scheme"] in {"all", "2021", "2022", "2025"}
    assert fields["semester"] in {"all", *map(str, range(1, 9))}
    assert fields["branch"] in {"all"} | BRANCHES
    lines = body.splitlines()
    assert lines[0] == SAMPLE_LINE
    assert f"# {fields['title']}" in lines
    assert 150 <= len(body.split()) <= 450, path.name
    assert not FORBIDDEN.search(body + fields["title"]), FORBIDDEN.search(body).group(0)
    assert "|" not in body and "](" not in body and "![" not in body
    assert not re.search(r"\*|(^|\s)_\w|\w_(\s|$)", body), path.name
    assert re.search(r"^Ref: \S+", body, re.MULTILINE), path.name
    assert (fields["scheme"], fields["semester"], fields["branch"]) == LABELS[index + 1]


def test_the_branch_notice_and_the_revision():
    docs = documents()
    _, cs, _ = docs[10]
    assert (cs["scheme"], cs["semester"], cs["branch"]) == ("2022", "5", "CS")
    _, revised, body = docs[11]
    assert revised["replaces"] == docs[0][1]["title"]
    assert "rs 750" in body.lower()
    assert "rs 500" in docs[0][2].lower()
    assert all("replaces" not in fields for _, fields, _ in docs[:11])


def valid_profile(row: dict[str, str]) -> bool:
    return (
        row["scheme"] in {"2021", "2022", "2025"}
        and row["semester"] in set(map(str, range(1, 9)))
        and row["branch"] in BRANCHES
    )


def subject_codes() -> set[str]:
    with (PROJECT / "data" / "subjects.csv").open(encoding="utf-8", newline="") as file:
        return {row["code"] for row in csv.DictReader(file) if row["scheme"] == "2022"}


def phrase_ok(phrase: str) -> bool:
    return 3 <= len(phrase.split()) <= 8 and "#" not in phrase and not phrase.startswith("-")


def test_retrieval_set():
    data = rows("retrieval.csv")
    assert list(data[0]) == ["question", "scheme", "semester", "branch", "expected"]
    assert len(data) == 60
    assert all(valid_profile(row) and row["question"].strip() for row in data)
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
    assert all(r["expected"].lower() in docs[10][2].lower() for r in cs)
    common = " ".join(body for _, _, body in docs[:3]).lower()
    assert all(r["expected"].lower() in common for r in ec)
    assert all(r["expected"].lower() not in common for r in cs)
    assert all(r["expected"].lower() not in docs[10][2].lower() for r in ec)


def test_answers_set():
    data = rows("answers.csv")
    assert list(data[0]) == ["question", "scheme", "semester", "branch", "expect"]
    assert len(data) == 40
    assert all(valid_profile(row) and row["expect"].strip() for row in data)
    assert sum(row["expect"] == "NOT_FOUND" for row in data) == 10
    assert len({row["question"].lower() for row in data}) == 40
    assert len({row["expect"].lower() for row in data if row["expect"] != "NOT_FOUND"}) >= 20
    text = all_text()
    assert all(r["expect"].lower() in text for r in data if r["expect"] != "NOT_FOUND")
