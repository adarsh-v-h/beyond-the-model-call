from dataclasses import replace
from datetime import date

import cv2
import numpy as np
import pytest

from app.adapters.fakes import FakeScanReader
from app.adapters.ports import Block, Page
from app.config import load_config
from app.documents.ingest import ingest
from app.parts import build_parts
from tests.grids import table


class SeeingReader(FakeScanReader):
    def read(self, image):
        self.seen = image
        return super().read(image)


def tilted_png():
    page = np.full((1400, 1000, 3), 255, dtype=np.uint8)
    for i in range(24):
        line = (90, 120 + i * 50)
        cv2.putText(
            page, f"Rule {i} of the hall", line, cv2.FONT_HERSHEY_SIMPLEX, 1.4, (0, 0, 0), 3
        )
    cv2.rectangle(page, (450, 1320), (550, 1380), (30, 30, 220), -1)
    matrix = cv2.getRotationMatrix2D((500, 700), 3, 1)
    tilted = cv2.warpAffine(page, matrix, (1000, 1400), borderValue=(255, 255, 255))
    return cv2.imencode(".png", tilted)[1].tobytes()


def upload(conn, parts, data):
    return ingest(
        conn,
        parts,
        load_config(),
        data,
        "lab.png",
        "Lab notice",
        date(2026, 12, 1),
        "admin",
        "2022",
        "5",
    )


def test_a_scan_with_headings_and_a_table_becomes_pieces(conn, settings):
    blocks = [
        Block("heading", "Fees"),
        Block("table", "", table([["Service", "Late"], ["Repeat slot", "Rs 515"]])),
        Block("heading", "Steps"),
        Block("text", "Report 25 minutes before your slot."),
        Block("image", ""),
    ]
    parts = replace(build_parts(settings, fake=True), scan_reader=FakeScanReader([blocks]))
    document_id = upload(conn, parts, tilted_png())
    rows = conn.execute(
        "select text, page_no, scheme, semester, status from chunks "
        "where document_id = %s and embedding is not null order by id",
        (document_id,),
    ).fetchall()
    assert rows == [
        ("Lab notice\nSteps\n\nReport 25 minutes before your slot.", 1, "2022", "5", "pending"),
        ("Lab notice\nFees\n\nService: Repeat slot; Late: Rs 515.", 1, "2022", "5", "pending"),
    ]


def test_the_admin_sees_the_straight_page_that_was_read_and_the_upload_is_kept(conn, settings):
    reader = SeeingReader([[Block("text", "Rules of the hall.")]])
    parts = replace(build_parts(settings, fake=True), scan_reader=reader)
    data = tilted_png()
    document_id = upload(conn, parts, data)
    saved = parts.file_store.load(f"documents/{document_id}/page-1.png")
    shown = cv2.imdecode(np.frombuffer(saved, np.uint8), cv2.IMREAD_COLOR)[:, :, ::-1]
    sent = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)[:, :, ::-1]
    assert np.array_equal(shown, reader.seen)
    assert not np.array_equal(shown, sent)
    assert parts.file_store.load(f"documents/{document_id}/original.png") == data


class OnePage:
    def __init__(self, text, image):
        self.page = Page(1, text, image)

    def pages(self, data):
        return [self.page]


@pytest.mark.parametrize(("text", "digital"), [("x" * 30, True), (f"  {'x' * 29}  ", False)])
def test_every_page_is_read_but_only_a_scan_is_made_straight(conn, settings, text, digital):
    tilted = cv2.imdecode(np.frombuffer(tilted_png(), np.uint8), cv2.IMREAD_COLOR)[:, :, ::-1]
    reader = SeeingReader([[Block("text", "Read from the scan.")]])
    parts = replace(
        build_parts(settings, fake=True),
        scan_reader=reader,
        pdf_reader=OnePage(text, np.ascontiguousarray(tilted)),
    )
    document_id = upload(conn, parts, b"file")
    saved = parts.file_store.load(f"documents/{document_id}/page-1.png")
    shown = cv2.imdecode(np.frombuffer(saved, np.uint8), cv2.IMREAD_COLOR)[:, :, ::-1]
    assert np.array_equal(shown, tilted) is digital
    assert np.array_equal(shown, reader.seen)
    kept = conn.execute("select text from blocks where document_id = %s", (document_id,)).fetchall()
    assert kept == [("x" * 30 if digital else "Read from the scan.",)]
