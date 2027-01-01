import io
from collections import defaultdict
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
from app.adapters.ports import Block, UnsupportedFile
from app.config import load_config
from app.documents.categories import fill_sample_vectors, suggest_category
from app.documents.ingest import ingest
from app.documents.subjects import load_subjects
from app.parts import build_parts
from app.settings import PROJECT_DIR
from tests.grids import table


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


def test_a_fake_scan_reader_without_pages_reads_nothing():
    reader = FakeScanReader([])
    page = np.zeros((10, 10, 3), dtype=np.uint8)
    assert [reader.read(page), reader.read(page)] == [[], []]


def test_pdfium_reader_gives_every_word_with_its_place_on_the_picture():
    page = PdfiumReader().pages(pdf_bytes(["Exam  hall A101", "Fee: Rs 500"]))[0]
    assert [word.text for word in page.words] == ["Exam", "hall", "A101", "Fee:", "Rs", "500"]
    for word in page.words:
        inside = page.image[int(word.y0) : int(word.y1) + 1, int(word.x0) : int(word.x1) + 1]
        assert inside.min() < 100
    exam, hall, fee = page.words[0], page.words[1], page.words[3]
    assert exam.x1 < hall.x0 and exam.y1 < fee.y0
    assert abs(exam.x0 - 72 * 200 / 72) < 6
    ink = np.argwhere(page.image.min(axis=2) < 100)
    assert abs(ink[:, 0].min() - min(word.y0 for word in page.words)) < 4
    assert abs(ink[:, 1].max() - max(word.x1 for word in page.words)) < 4


def test_words_of_a_turned_page_are_where_the_picture_shows_them():
    document = pdfium.PdfDocument(pdf_bytes(["Exam hall A101"]))
    document[0].set_rotation(90)
    out = io.BytesIO()
    document.save(out)
    page = PdfiumReader().pages(out.getvalue())[0]
    assert page.image.shape[1] > page.image.shape[0]
    ink = np.argwhere(page.image.min(axis=2) < 100)
    top, left = ink.min(axis=0)
    bottom, right = ink.max(axis=0)
    assert abs(min(word.x0 for word in page.words) - left) < 6
    assert abs(max(word.x1 for word in page.words) - right) < 6
    assert abs(min(word.y0 for word in page.words) - top) < 6
    assert abs(max(word.y1 for word in page.words) - bottom) < 6


def test_a_hyphen_at_the_end_of_a_line_ends_its_word():
    page = PdfiumReader().pages(pdf_bytes(["The exam-", "ination hall"]))[0]
    assert [word.text for word in page.words] == ["The", "exam-", "ination", "hall"]
    assert page.words[1].y1 < page.words[2].y0


def test_words_outside_the_visible_page_are_left_out():
    out = io.BytesIO()
    c = canvas.Canvas(out)
    c.drawString(72, 700, "Inside")
    c.drawString(72, 5000, "Above")
    c.drawString(-900, 700, "Beside")
    c.save()
    assert [word.text for word in PdfiumReader().pages(out.getvalue())[0].words] == ["Inside"]


def test_an_uploaded_picture_has_no_words():
    picture = png_bytes(np.full((200, 400, 3), 255, dtype=np.uint8))
    assert PdfiumReader().pages(picture)[0].words == []


def test_fake_scan_reader_returns_scripted_pages_in_order():
    first = [Block("text", "a")]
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
    rows = [
        ["", "B.E. (2022 Scheme)"],
        ["", "V"],
        ["Date, Day", "2.00pm to 5.00pm"],
        ["12-01-2027, Tuesday", "B**501"],
    ]
    return image, [Block("table", "", table(rows, 3))]


def test_ingest_a_scanned_timetable_gives_one_piece_per_branch(conn, settings):
    image, blocks = timetable_scan()
    parts = fake_parts(settings, [blocks])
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
    blocks = [Block("text", "Revaluation results are out.\nApply within 7 days.")]
    parts = fake_parts(settings, [blocks])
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
    parts = fake_parts(settings, [[]])
    parts.scan_reader.read(image)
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
    texts = defaultdict(str)
    for row in chunks_of(conn, doc_id):
        texts[row[2:5]] += row[0] + "\n"
    cs5 = texts[("2022", "5", "CS")]
    assert "12-01-2027, Tuesday: BCS501 Software Engineering and Project Management" in cs5
    assert "19-01-2027, Tuesday: BCS502 Computer Networks" in cs5
    assert "BCS401" not in cs5
    assert "BCS401" in texts[("2022", "4", "CS")]
    assert "1BCS302" in texts[("2025", "3", "CS")]
    assert "BCS301" in texts[("2022", "3", "CS")]
