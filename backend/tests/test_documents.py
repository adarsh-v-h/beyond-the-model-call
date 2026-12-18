import io
from dataclasses import replace
from datetime import date

import cv2
import numpy as np
import pypdfium2 as pdfium
import pytest
from reportlab.pdfgen import canvas

from app.adapters.fakes import FakeEmbedder, FakeScanReader, InMemoryFileStore
from app.adapters.file_store import LocalFileStore
from app.adapters.pdf_reader import PdfiumReader
from app.adapters.ports import TextBox, UnsupportedFile
from app.config import load_config
from app.documents.categories import fill_sample_vectors, suggest_category
from app.documents.ingest import ingest
from app.documents.subjects import load_subjects
from app.parts import build_parts
from app.settings import PROJECT_DIR


def pdf_bytes(*pages):
    out = io.BytesIO()
    c = canvas.Canvas(out)
    for lines in pages:
        y = 780
        for line in lines:
            c.drawString(72, y, line)
            y -= 40
        c.showPage()
    c.save()
    return out.getvalue()


def png_bytes(image):
    return cv2.imencode(".png", image)[1].tobytes()


def test_pdfium_reader_gives_text_and_200_dpi_images():
    pages = PdfiumReader().pages(pdf_bytes(["Phones are not allowed in the hall."], ["Page two"]))
    assert [p.number for p in pages] == [1, 2]
    assert "Phones are not allowed" in pages[0].text
    assert pages[0].image.dtype == np.uint8
    assert pages[0].image.shape[2] == 3
    assert abs(pages[0].image.shape[1] - round(595 * 200 / 72)) <= 2


def test_pdfium_reader_takes_an_image_as_one_scanned_page():
    image = np.full((100, 80, 3), 255, dtype=np.uint8)
    image[10:20, 10:20] = (255, 0, 0)
    (page,) = PdfiumReader().pages(png_bytes(np.ascontiguousarray(image[:, :, ::-1])))
    assert (page.number, page.text) == (1, "")
    assert page.image.shape == (100, 80, 3)
    assert tuple(page.image[15, 15]) == (255, 0, 0)


def test_pdfium_reader_refuses_other_files():
    for data in (b"just some text", b"%PDF-1.7 but not really", b"\x89PNG\r\n\x1a\nbroken"):
        with pytest.raises(UnsupportedFile):
            PdfiumReader().pages(data)


@pytest.mark.parametrize("store_kind", ["memory", "local"])
def test_file_stores_save_load_and_refuse_bad_keys(tmp_path, store_kind):
    store = InMemoryFileStore() if store_kind == "memory" else LocalFileStore(tmp_path)
    store.save("documents/1/page-1.png", b"abc")
    assert store.load("documents/1/page-1.png") == b"abc"
    with pytest.raises(KeyError):
        store.load("documents/1/page-2.png")
    for bad in ["../x", "/etc/x", "documents/../../x"]:
        with pytest.raises(ValueError):
            store.save(bad, b"x")


def test_fake_scan_reader_returns_scripted_pages_in_order():
    first = [TextBox("a", 0, 0, 1, 1)]
    reader = FakeScanReader([first, []])
    image = np.zeros((2, 2, 3), dtype=np.uint8)
    assert reader.read(image) == first
    assert reader.read(image) == []
    with pytest.raises(AssertionError):
        reader.read(image)


def test_subject_list_holds_the_real_codes():
    subjects = load_subjects()
    assert len(subjects) >= 120
    assert subjects["2022", "BCS501"] == "Software Engineering and Project Management"
    assert subjects["2022", "BCS502"] == "Computer Networks"
    assert subjects["2022", "BCS503"] == "Theory of Computation"


def test_category_samples_are_seeded_from_the_design(conn):
    rows = conn.execute("select category, sample_question from category_samples").fetchall()
    assert len(rows) == 52
    assert ("Exam day", "Calculator allowed?") in rows
    assert all(q.endswith("?") and q == q.strip() for _, q in rows)


def test_sample_vectors_are_filled_once_per_model(conn):
    embedder = FakeEmbedder()
    assert fill_sample_vectors(conn, embedder) == 52
    assert fill_sample_vectors(conn, embedder) == 0

    class Renamed(FakeEmbedder):
        model_name = "other-model"

    assert fill_sample_vectors(conn, Renamed()) == 52


def test_suggest_category_picks_the_closest_sample(conn):
    embedder = FakeEmbedder()
    assert suggest_category(conn, embedder.embed_query("revaluation fee last date")) is None
    fill_sample_vectors(conn, embedder)
    assert suggest_category(conn, embedder.embed_query("revaluation fee last date")) == (
        "Revaluation"
    )


def fake_parts(settings, scans=()):
    return replace(build_parts(settings, fake=True), scan_reader=FakeScanReader(list(scans)))


def chunks_of(conn, doc_id):
    return conn.execute(
        "select text, page_no, scheme, semester, branch, category, status, embedding_model "
        "from chunks where document_id = %s and embedding is not null order by id",
        (doc_id,),
    ).fetchall()


def test_ingest_a_digital_pdf(conn, settings):
    parts = fake_parts(settings)
    fill_sample_vectors(conn, parts.embedder)
    data = pdf_bytes(["CSE project submission is due on 10 January 2027.", "Submit it online."])
    doc_id = ingest(
        conn,
        parts,
        load_config(),
        data,
        "notice.pdf",
        "CS project notice",
        date(2026, 12, 1),
        "admin",
        "2022",
        "5",
    )
    doc = conn.execute(
        "select title, status, page_count, file_path, issued_on from documents where id = %s",
        (doc_id,),
    ).fetchone()
    assert doc == (
        "CS project notice",
        "pending",
        1,
        f"documents/{doc_id}/original.pdf",
        date(2026, 12, 1),
    )
    rows = chunks_of(conn, doc_id)
    assert len(rows) == 1
    text, page_no, scheme, semester, branch, category, status, model = rows[0]
    assert text.startswith("CS project notice\n")
    assert "10 January 2027" in text
    assert (page_no, scheme, semester, branch, status, model) == (
        1,
        "2022",
        "5",
        "CS",
        "pending",
        "fake-embedder",
    )
    assert category is not None
    assert parts.file_store.load(f"documents/{doc_id}/original.pdf") == data
    assert parts.file_store.load(f"documents/{doc_id}/page-1.png")[:8] == b"\x89PNG\r\n\x1a\n"


def timetable_scan():
    xs, ys = [40, 240, 440], [40, 100, 160, 220, 280]
    image = np.full((320, 480, 3), 255, dtype=np.uint8)
    for y in ys:
        cv2.line(image, (xs[0], y), (xs[-1], y), (0, 0, 0), 2)
    for x in xs:
        cv2.line(image, (x, ys[0]), (x, ys[-1]), (0, 0, 0), 2)
    boxes = [
        TextBox("B.E. (2022 Scheme)", 260, 55, 420, 85),
        TextBox("V", 330, 115, 345, 145),
        TextBox("Date, Day", 60, 175, 200, 205),
        TextBox("2.00pm to 5.00pm", 260, 175, 420, 205),
        TextBox("12-01-2027, Tuesday", 50, 235, 230, 265),
        TextBox("B**501", 300, 235, 380, 265),
    ]
    return image, boxes


def test_ingest_a_scanned_timetable_gives_one_piece_per_branch(conn, settings):
    image, boxes = timetable_scan()
    parts = fake_parts(settings, [boxes])
    doc_id = ingest(
        conn,
        parts,
        load_config(),
        png_bytes(image),
        "tt.png",
        "Timetable",
        date(2026, 11, 30),
        "admin",
        "all",
        "all",
    )
    rows = chunks_of(conn, doc_id)
    assert [r[4] for r in rows] == ["CS", "CV", "EC", "EE", "IS", "ME"]
    assert all(r[2:4] == ("2022", "5") for r in rows)
    assert all(r[5] == "Timetable and hall ticket" for r in rows)
    assert rows[0][0] == (
        "Timetable\n"
        "B.E. 2022 scheme, semester 5, CS. Exam time: 2.00pm to 5.00pm.\n"
        "12-01-2027, Tuesday: BCS501 Software Engineering and Project Management"
    )
    assert conn.execute("select file_path from documents where id = %s", (doc_id,)).fetchone() == (
        f"documents/{doc_id}/original.png",
    )


def test_ingest_a_scan_without_a_table_reads_it_as_text(conn, settings):
    image = np.full((200, 400, 3), 255, dtype=np.uint8)
    boxes = [
        TextBox("Apply within 7 days.", 10, 40, 200, 60),
        TextBox("Revaluation results are out.", 10, 10, 200, 30),
    ]
    parts = fake_parts(settings, [boxes])
    doc_id = ingest(
        conn,
        parts,
        load_config(),
        png_bytes(image),
        "r.png",
        "Revaluation",
        date(2026, 12, 1),
        "admin",
        "2022",
        "all",
    )
    rows = chunks_of(conn, doc_id)
    assert len(rows) == 1
    assert rows[0][0] == "Revaluation\n\nRevaluation results are out. Apply within 7 days."
    assert rows[0][2:5] == ("2022", "all", None)


def test_ingest_saves_nothing_when_reading_fails(conn, settings):
    image = np.full((200, 400, 3), 255, dtype=np.uint8)
    parts = fake_parts(settings)
    before = conn.execute("select count(*) from documents").fetchone()[0]
    with pytest.raises(AssertionError):
        ingest(
            conn,
            parts,
            load_config(),
            png_bytes(image),
            "x.png",
            "X",
            date(2026, 12, 1),
            "admin",
            "all",
            "all",
        )
    assert conn.execute("select count(*) from documents").fetchone()[0] == before
    assert parts.file_store.files == {}


def test_ingest_leaves_no_rows_when_a_file_cannot_be_written(conn, settings):
    class FullDisk(InMemoryFileStore):
        def save(self, key, data):
            raise OSError("no space left")

    parts = replace(fake_parts(settings), file_store=FullDisk())
    before = conn.execute("select count(*) from documents").fetchone()[0]
    with pytest.raises(OSError, match="no space left"):
        ingest(
            conn,
            parts,
            load_config(),
            pdf_bytes(["Phones are not allowed in the examination hall."]),
            "x.pdf",
            "X",
            date(2026, 12, 1),
            "admin",
            "all",
            "all",
        )
    assert conn.execute("select count(*) from documents").fetchone()[0] == before


TIMETABLE = PROJECT_DIR / "data" / "source" / "UG-PG Final Time Table Dec.26-Jan.27.pdf"


@pytest.mark.model
def test_real_timetable_page_3_keeps_each_code_under_its_semester(conn, settings):
    if not TIMETABLE.exists():
        pytest.skip("the timetable PDF is not in data/source")
    source = pdfium.PdfDocument(TIMETABLE)
    one = pdfium.PdfDocument.new()
    one.import_pages(source, [2])
    out = io.BytesIO()
    one.save(out)
    parts = replace(
        build_parts(settings, fake=False), embedder=FakeEmbedder(), file_store=InMemoryFileStore()
    )
    doc_id = ingest(
        conn,
        parts,
        load_config(),
        out.getvalue(),
        "tt.pdf",
        "Time table",
        date(2026, 11, 30),
        "admin",
        "all",
        "all",
    )
    texts = {(r[2], r[3], r[4]): r[0] for r in chunks_of(conn, doc_id)}
    cs5 = texts[("2022", "5", "CS")]
    assert "12-01-2027, Tuesday: BCS501 Software Engineering and Project Management" in cs5
    assert "19-01-2027, Tuesday: BCS502 Computer Networks" in cs5
    assert "BCS401" not in cs5
    assert "BCS401" in texts[("2022", "4", "CS")]
    assert "1BCS302" in texts[("2025", "3", "CS")]
    assert "BCS301" in texts[("2022", "3", "CS")]
