import io
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.adapters.fakes import FakeEmbedder
from app.adapters.pdf_reader import PdfiumReader
from app.documents.categories import fill_sample_vectors
from scripts.client import default_url
from scripts.demo.documents import SAMPLE_LINE, DemoDocument, read_all, read_document, to_pdf
from scripts.demo.load import (
    TIMETABLE_ISSUED_ON,
    TIMETABLE_PAGES,
    TIMETABLE_TITLE,
    label_fixes,
    load,
)
from scripts.eval.answers import check, counts_as_call
from scripts.eval.retrieval import Row, read_rows, report_ranks, score


def write(folder: Path, name: str, front: str, body: str) -> Path:
    path = folder / name
    path.write_text(f"---\n{front}\n---\n{body}", encoding="utf-8")
    return path


FRONT = "title: Frabjous fee notice\nissued_on: 2026-11-02\nscheme: all\nsemester: all\nbranch: all"
BODY = (
    f"{SAMPLE_LINE}\n\n# Frabjous fee notice\n\nRef: EXAM/2026/001\n\n## Late fee\n\n"
    "The frabjous late fee is Rs 500 and must be paid by 5 January.\n\n"
    "- Pay at the bursar counter\n- Keep the receipt\n"
)


def demo(title: str, body: str, branch: str = "all", replaces: str | None = None) -> DemoDocument:
    return DemoDocument(
        path=Path(f"{title}.md"),
        title=title,
        issued_on=date(2026, 11, 2),
        scheme="all",
        semester="all",
        branch=branch,
        replaces=replaces,
        body=f"{SAMPLE_LINE}\n\n# {title}\n\n{body}\n",
    )


def test_read_document(tmp_path):
    path = write(tmp_path, "01-fee.md", FRONT + "\nreplaces: Old notice", BODY)
    document = read_document(path)
    assert document == DemoDocument(
        path=path,
        title="Frabjous fee notice",
        issued_on=date(2026, 11, 2),
        scheme="all",
        semester="all",
        branch="all",
        replaces="Old notice",
        body=BODY,
    )
    assert read_document(write(tmp_path, "02-fee.md", FRONT, BODY)).replaces is None


@pytest.mark.parametrize(
    ("front", "body"),
    [
        (FRONT.replace("branch: all", ""), BODY),
        (FRONT.replace("2026-11-02", "2 Nov 2026"), BODY),
        (FRONT, BODY.replace(SAMPLE_LINE, "Exam section circular.")),
    ],
)
def test_read_document_refuses_a_bad_file(tmp_path, front, body):
    with pytest.raises(ValueError, match="03-bad.md"):
        read_document(write(tmp_path, "03-bad.md", front, body))


def test_read_all_in_name_order(tmp_path):
    write(tmp_path, "02-b.md", FRONT.replace("Frabjous fee notice", "B"), BODY)
    write(tmp_path, "01-a.md", FRONT.replace("Frabjous fee notice", "A"), BODY)
    (tmp_path / "notes.txt").write_text("not a document")
    assert [d.title for d in read_all(tmp_path)] == ["A", "B"]


def test_to_pdf_gives_readable_text_with_sample_on_every_page(tmp_path):
    long_body = (
        BODY + "\n\n".join(f"Paragraph {n} of the frabjous rules." for n in range(400)) + "\n"
    )
    document = read_document(write(tmp_path, "01-fee.md", FRONT, long_body))
    pages = PdfiumReader().pages(to_pdf(document))
    assert len(pages) >= 2
    assert all("Sample" in page.text for page in pages)
    text = " ".join(page.text for page in pages)
    assert "Frabjous fee notice" in text
    assert "Rs 500" in text
    assert "Keep the receipt" in text
    assert "##" not in text
    assert "# Frabjous" not in text


def timetable_pdf(pages: int) -> bytes:
    buffer = io.BytesIO()
    page = canvas.Canvas(buffer, pagesize=A4)
    for n in range(1, pages + 1):
        page.drawString(60, 780, f"Snicker time table page {n}, the vorpal rules for the hall.")
        page.showPage()
    page.save()
    return buffer.getvalue()


def documents_by_title(client) -> dict[str, dict]:
    return {row["title"]: row for row in client.get("/api/admin/documents").json()}


@pytest.fixture
def category_samples(pool):
    with pool.connection() as c:
        fill_sample_vectors(c, FakeEmbedder())
        c.commit()
    yield
    with pool.connection() as c:
        c.execute("update category_samples set embedding = null, embedding_model = null")
        c.commit()


def test_load_uploads_patches_and_approves(client, tmp_path, category_samples):
    original = demo(
        "Frabjous fee notice",
        "Ref: EXAM/2026/001\n\nThe frabjous late fee is Rs 500 and must be paid by 5 January "
        "at the bursar counter with the receipt kept safe.",
    )
    revised = demo(
        "Revised frabjous fee notice",
        "Ref: EXAM/2026/009\n\nThe frabjous late fee is Rs 750 and must be paid by 9 January "
        "at the bursar counter with the receipt kept safe.",
        replaces="Frabjous fee notice",
    )
    decoy = demo(
        "Frabjous fee reminder",
        "Ref: EXAM/2026/002\n\nThe frabjous late fee is Rs 500 and must be paid by 5 January "
        "at the bursar counter with the receipt kept safe.",
    )
    lab = DemoDocument(
        path=Path("11-jabberwock-lab.md"),
        title="Jabberwock lab notice",
        issued_on=date(2026, 12, 3),
        scheme="2022",
        semester="5",
        branch="CS",
        replaces=None,
        body=f"{SAMPLE_LINE}\n\n# Jabberwock lab notice\n\nRef: EXAM/2026/010\n\n"
        "The jabberwock lab exams start on 2 January in the main block.\n",
    )
    timetable = tmp_path / "timetable.pdf"
    timetable.write_bytes(timetable_pdf(8))

    approved = load(client, [decoy, original, revised, lab], timetable)

    rows = documents_by_title(client)
    titles = [
        TIMETABLE_TITLE,
        "Frabjous fee reminder",
        "Frabjous fee notice",
        "Revised frabjous fee notice",
        "Jabberwock lab notice",
    ]
    assert approved == [rows[title]["id"] for title in titles]
    assert all(rows[title]["status"] == "approved" for title in titles)
    timetable_detail = client.get(f"/api/admin/documents/{rows[titles[0]]['id']}").json()
    assert f"pages 1 to {TIMETABLE_PAGES}" in TIMETABLE_TITLE
    assert timetable_detail["pages"] == TIMETABLE_PAGES
    assert timetable_detail["issued_on"] == TIMETABLE_ISSUED_ON.isoformat() == "2026-11-20"
    timetable_text = " ".join(piece["text"] for piece in timetable_detail["pieces"])
    assert all(f"page {n}," in timetable_text for n in range(1, TIMETABLE_PAGES + 1))
    assert f"page {TIMETABLE_PAGES + 1}," not in timetable_text
    assert {piece["branch"] for piece in timetable_detail["pieces"]} == {"all"}
    reminder = client.get(f"/api/admin/documents/{rows['Frabjous fee reminder']['id']}").json()
    assert {piece["status"] for piece in reminder["pieces"]} == {"approved"}
    first = client.get(f"/api/admin/documents/{rows['Frabjous fee notice']['id']}").json()
    assert {piece["status"] for piece in first["pieces"]} == {"replaced"}
    second = client.get(f"/api/admin/documents/{rows['Revised frabjous fee notice']['id']}").json()
    assert {piece["status"] for piece in second["pieces"]} == {"approved"}
    lab_detail = client.get(f"/api/admin/documents/{rows['Jabberwock lab notice']['id']}").json()
    assert {(p["scheme"], p["semester"], p["branch"]) for p in lab_detail["pieces"]} == {
        ("2022", "5", "CS")
    }
    assert lab_detail["issued_on"] == "2026-12-03"

    count = len(client.get("/api/admin/documents").json())
    assert load(client, [decoy, original, revised, lab], timetable) == []
    assert len(client.get("/api/admin/documents").json()) == count


def upload(client, document: DemoDocument) -> int:
    response = client.post(
        "/api/admin/documents",
        data={
            "title": document.title,
            "issued_on": document.issued_on.isoformat(),
            "scheme": document.scheme,
            "semester": document.semester,
        },
        files={"file": ("left.pdf", to_pdf(document), "application/pdf")},
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_load_finishes_a_document_that_a_failed_run_left_pending(client, category_samples):
    old = demo(
        "Borogove fee notice",
        "Ref: EXAM/2026/021\n\nThe borogove late fee is Rs 300 and must be paid by 5 January "
        "at the bursar counter with the receipt kept safe.",
    )
    new = demo(
        "Revised borogove fee notice",
        "Ref: EXAM/2026/022\n\nThe borogove late fee is Rs 350 and must be paid by 9 January "
        "at the bursar counter with the receipt kept safe.",
        replaces="Borogove fee notice",
    )
    (first,) = load(client, [old], None)
    left = upload(client, new)
    count = len(client.get("/api/admin/documents").json())

    assert load(client, [old, new], None) == [left]

    assert len(client.get("/api/admin/documents").json()) == count
    detail = client.get(f"/api/admin/documents/{left}").json()
    assert detail["status"] == "approved"
    assert {piece["branch"] for piece in detail["pieces"]} == {"all"}
    replaced = client.get(f"/api/admin/documents/{first}").json()["pieces"]
    assert {piece["status"] for piece in replaced} == {"replaced"}


def test_load_skips_a_withdrawn_document(client, category_samples):
    document = demo("Tove hall notice", "Ref: EXAM/2026/031\n\nThe tove hall opens at 9 am.")
    (loaded,) = load(client, [document], None)
    assert client.post(f"/api/admin/documents/{loaded}/withdraw").status_code == 200
    assert load(client, [document], None) == []
    rows = [row for row in client.get("/api/admin/documents").json() if row["id"] >= loaded]
    assert [row["status"] for row in rows] == ["withdrawn"]


def test_load_stops_on_a_refused_upload(client):
    bad = DemoDocument(
        path=Path("bad.md"),
        title="Mome rath notice",
        issued_on=date(2026, 11, 2),
        scheme="2030",
        semester="all",
        branch="all",
        replaces=None,
        body=f"{SAMPLE_LINE}\n\n# Mome rath notice\n\nThe mome raths outgrabe.\n",
    )
    with pytest.raises(RuntimeError, match="422"):
        load(client, [bad], None)


def test_read_rows(tmp_path):
    path = tmp_path / "rows.csv"
    path.write_text(
        'question,scheme,semester,branch,expected\n"Late fee, how much?",2022,5,CS,Rs 500\n'
        "who won the match,2022,5,CS,\n",
        encoding="utf-8",
    )
    assert read_rows(path) == [
        Row("Late fee, how much?", "2022", "5", "CS", "Rs 500"),
        Row("who won the match", "2022", "5", "CS", ""),
    ]


def test_score():
    rows = [
        Row("q1", "2022", "5", "CS", "late fee is rs 500"),
        Row("q2", "2022", "5", "CS", "Thirty minutes"),
        Row("q3", "2022", "5", "CS", "never there"),
        Row("q4", "2022", "5", "CS", ""),
    ]
    results = [
        [("The LATE FEE IS RS 500 now.", 0.72), ("other", 0.5)],
        [("other", 0.9), ("x", 0.8), ("Report thirty\n  minutes early.", 0.62)],
        [("nothing", 0.7)],
        [("cricket", 0.47)],
    ]
    report = score(rows, results, (1, 3, 5))
    assert (report["on_topic"], report["off_topic"]) == (3, 1)
    assert report["hit_at"] == {1: 0.333, 3: 0.667, 5: 0.667}
    assert sorted(report["thresholds"]) == [
        0.4,
        0.45,
        0.5,
        0.55,
        0.6,
        0.65,
        0.7,
        0.75,
        0.8,
    ]
    assert report["thresholds"][0.45] == {"kept": 0.667, "noise": 1.0}
    assert report["thresholds"][0.5] == {"kept": 0.667, "noise": 0.0}
    assert report["thresholds"][0.65] == {"kept": 0.333, "noise": 0.0}
    assert report["thresholds"][0.75] == {"kept": 0.0, "noise": 0.0}


def test_the_noise_comes_from_the_highest_score_wherever_it_stands():
    rows = [Row("q", "2022", "5", "CS", "")]
    report = score(rows, [[("cricket", 0.42), ("hall", 0.61), ("fee", 0.5)]], (1, 3))
    assert report["thresholds"][0.6] == {"kept": 0.0, "noise": 1.0}
    assert report["thresholds"][0.65] == {"kept": 0.0, "noise": 0.0}


def test_score_with_no_rows_of_a_kind():
    report = score([Row("q", "2022", "5", "CS", "")], [[]], (1, 7))
    assert report["hit_at"] == {1: 0.0, 7: 0.0}
    assert report["thresholds"][0.4] == {"kept": 0.0, "noise": 0.0}


@pytest.mark.parametrize(
    ("top_k", "ranks"),
    [(12, (1, 3, 12)), (10, (1, 3, 10)), (3, (1, 3)), (2, (1, 2)), (1, (1,))],
)
def test_the_reported_ranks_follow_the_search_depth(top_k, ranks):
    assert report_ranks(top_k) == ranks


def test_the_default_url_comes_from_the_settings():
    settings = SimpleNamespace(backend_host="127.0.0.2", backend_port=8123)
    assert default_url(settings) == "http://127.0.0.2:8123"


def test_check():
    done = [
        ("token", {"text": "Rs"}),
        ("done", {"answer": "The late fee is RS 750.", "path": "new"}),
    ]
    fallback = [("fallback", {"kind": "not_found", "message": "Ask.", "path": "fallback"})]
    assert check("Rs 750", done) is True
    assert check("Rs 500", done) is False
    assert check("NOT_FOUND", fallback) is True
    assert check("NOT_FOUND", done) is False
    assert check("Rs 750", fallback) is False
    assert check("Rs 750", []) is False
    busy = [("fallback", {"kind": "error", "message": "Busy.", "path": "error"})]
    assert check("NOT_FOUND", busy) is False
    other = [("fallback", {"kind": "off_topic", "message": "Exams only.", "path": "fallback"})]
    assert check("OFF_TOPIC", other) is True
    assert check("NOT_FOUND", other) is False
    assert check("OFF_TOPIC", fallback) is False
    assert check("OFF_TOPIC", busy) is False
    assert check("OFF_TOPIC", done) is False


@pytest.mark.parametrize(
    ("path", "counts"),
    [
        ("new", True),
        ("fallback", True),
        ("error", True),
        ("", True),
        ("exact", False),
        ("clarify", False),
    ],
)
def test_every_question_that_may_reach_the_model_counts_as_a_call(path, counts):
    assert counts_as_call(path) is counts


def test_label_fixes_fill_only_missing_labels_from_the_document():
    piece = {"scheme": "2021", "semester": None, "branch": None, "category": "Results"}
    assert label_fixes(piece, "all", "all", "all") == {"semester": "all", "branch": "all"}
    full = {"scheme": "2022", "semester": "5", "branch": "CS", "category": "Results"}
    assert label_fixes(full, "all", "all", "all") == {}
    assert label_fixes({**full, "scheme": None}, "2022", "5", "CS") == {"scheme": "2022"}
