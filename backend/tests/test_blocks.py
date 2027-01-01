import io
import json
from dataclasses import replace
from datetime import date

import cv2
import numpy as np
import psycopg
import pytest
from reportlab.pdfgen import canvas

from app.adapters.fakes import FakeScanReader, InMemoryFileStore
from app.adapters.ports import Block, Cell, Table
from app.config import load_config
from app.documents.blocks import crop, from_json, to_json
from app.documents.ingest import ingest
from app.parts import build_parts
from tests.grids import table

DATES = Table(
    1,
    4,
    2,
    (
        Cell(0, 0, "Date"),
        Cell(0, 1, "Code"),
        Cell(1, 0, "12-01-2027", rows=2),
        Cell(1, 1, "BXX501"),
        Cell(2, 1, "BXX502"),
        Cell(3, 0, ""),
        Cell(3, 1, "BXX503"),
    ),
    lined=False,
)


def pixels(png):
    return cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)[:, :, ::-1]


def page_with(*boxes):
    page = np.full((1400, 1000, 3), 255, dtype=np.uint8)
    for x0, y0, x1, y1, colour in boxes:
        page[y0:y1, x0:x1] = colour
    return page


def one_scan():
    page = page_with((100, 280, 500, 420, (200, 30, 30)))
    return cv2.imencode(".png", page[:, :, ::-1])[1].tobytes()


def two_scans():
    out = io.BytesIO()
    pdf = canvas.Canvas(out)
    pdf.showPage()
    pdf.showPage()
    pdf.save()
    return out.getvalue()


def upload(conn, parts, *pages, name="scan.png", data=None):
    readers = replace(parts, scan_reader=FakeScanReader([list(blocks) for blocks in pages]))
    return ingest(
        conn,
        readers,
        load_config(),
        data or one_scan(),
        name,
        "Notice",
        date(2026, 12, 1),
        "admin",
        "2022",
        "5",
    )


@pytest.fixture
def parts(settings):
    return build_parts(settings, fake=True)


def test_a_cell_is_filled_down_and_across_only_when_asked():
    wide = Table(1, 2, 3, (Cell(0, 0, "A"), Cell(0, 1, "B", rows=2, columns=2), Cell(1, 0, "1")))
    assert wide.filled() == [["A", "B", "B"], ["1", "B", "B"]]
    assert DATES.filled() == [
        ["Date", "Code"],
        ["12-01-2027", "BXX501"],
        ["12-01-2027", "BXX502"],
        ["", "BXX503"],
    ]


def test_a_table_goes_to_json_and_back():
    marked = Table(
        1,
        2,
        1,
        (Cell(0, 0, "Fee"), Cell(1, 0, "500", read="5OO", checked=True, unsure=True)),
        grid=True,
    )
    for one in (DATES, marked, table([["Fee"], ["₹ 500"]])):
        assert from_json(json.loads(json.dumps(to_json(one)))) == one


def test_the_json_of_a_table_has_the_agreed_shape():
    assert to_json(Table(1, 2, 1, (Cell(0, 0, "Date"), Cell(1, 0, "")))) == {
        "header_rows": 1,
        "rows": 2,
        "columns": 1,
        "lined": True,
        "grid": False,
        "cells": [
            {
                "row": 0,
                "column": 0,
                "text": "Date",
                "rows": 1,
                "columns": 1,
                "read": None,
                "checked": False,
                "unsure": False,
            },
            {
                "row": 1,
                "column": 0,
                "text": "",
                "rows": 1,
                "columns": 1,
                "read": None,
                "checked": False,
                "unsure": False,
            },
        ],
    }


def test_a_crop_is_the_area_with_a_small_margin():
    page = page_with((100, 280, 500, 420, (200, 30, 30)))
    cut = pixels(crop(page, (100, 200, 500, 300)))
    assert cut.shape == (156, 416, 3)
    assert tuple(cut[78, 208]) == (200, 30, 30)
    assert tuple(cut[2, 2]) == (255, 255, 255)
    assert np.array_equal(cut, page[272:428, 92:508])


def test_a_crop_never_leaves_the_page():
    page = page_with()
    assert pixels(crop(page, (0, 0, 1000, 1000))).shape == (1400, 1000, 3)
    assert pixels(crop(page, (995, 998, 1000, 1000))).shape == (11, 13, 3)


def test_every_block_of_a_page_is_kept_in_order(conn, parts):
    document_id = upload(
        conn,
        parts,
        [
            Block("heading", "Dates", area=(100, 20, 500, 60)),
            Block("text", "All dates are final.", area=(100, 70, 900, 90)),
            Block("table", "", DATES, (100, 200, 500, 300)),
            Block("caption", "Table 1. Dates", area=(100, 310, 500, 330)),
            Block("image", "", area=(700, 20, 900, 120)),
        ],
    )
    rows = conn.execute(
        "select page_no, position, kind, title, area, text, to_check from blocks "
        "where document_id = %s order by page_no, position",
        (document_id,),
    ).fetchall()
    assert rows == [
        (1, 1, "heading", None, [100, 20, 500, 60], "Dates", 0),
        (1, 2, "text", None, [100, 70, 900, 90], "All dates are final.", 0),
        (1, 3, "table", "Table 1. Dates", [100, 200, 500, 300], "", 2),
        (1, 4, "caption", None, [100, 310, 500, 330], "Table 1. Dates", 0),
        (1, 5, "image", "Table 1. Dates", [700, 20, 900, 120], "", 0),
    ]


def test_a_table_is_kept_with_its_merged_and_empty_cells(conn, parts):
    document_id = upload(conn, parts, [Block("text", "Dates:"), Block("table", "", DATES)])
    rows = conn.execute(
        "select kind, content from blocks where document_id = %s order by position", (document_id,)
    ).fetchall()
    assert rows[0] == ("text", None)
    assert rows[1][0] == "table"
    assert from_json(rows[1][1]) == DATES


def test_tables_charts_and_images_are_cut_out_of_the_page(conn, parts):
    area = (100, 200, 500, 300)
    chart = Block("chart", "", table([["Year", "Passed"], ["2024", "78%"]]), area)
    blocks = [
        Block("text", "See below.", area=area),
        Block("table", "", DATES, area),
        chart,
        Block("image", "", area=area),
        replace(chart, area=None),
    ]
    document_id = upload(conn, parts, blocks)
    keys = [
        row[0]
        for row in conn.execute(
            "select image_key from blocks where document_id = %s order by position", (document_id,)
        )
    ]
    folder = f"documents/{document_id}"
    assert keys == [
        None,
        f"{folder}/page-1-block-2.png",
        f"{folder}/page-1-block-3.png",
        f"{folder}/page-1-block-4.png",
        None,
    ]
    page = pixels(parts.file_store.load(f"{folder}/page-1.png"))
    for key in keys[1:4]:
        assert np.array_equal(pixels(parts.file_store.load(key)), page[272:428, 92:508])
    assert len(parts.file_store.files) == 5


def test_pieces_of_a_table_point_to_it_and_text_pieces_do_not(conn, parts):
    long = table([["Room", "Note"], *[[f"R{i}", "word " * 48 + "end"] for i in range(8)]])
    document_id = upload(
        conn, parts, [Block("text", "Rooms of the hall."), Block("table", "", long)]
    )
    rows = conn.execute(
        "select b.position, b.document_id, c.text from chunks c "
        "left join blocks b on b.id = c.block_id where c.document_id = %s order by c.id",
        (document_id,),
    ).fetchall()
    assert [row[:2] for row in rows] == [(None, None), (2, document_id), (2, document_id)]
    assert rows[0][2] == "Notice\n\nRooms of the hall."


def test_every_page_counts_its_own_blocks_and_pieces_point_to_their_page(conn, parts):
    fees = table([["Service", "Fee"], ["Slot", "Rs 290"]])
    rooms = table([["Room", "Seats"], ["A101", "48"]])
    area = (100, 200, 500, 300)
    document_id = upload(
        conn,
        parts,
        [Block("text", "Fees:"), Block("table", "", fees, area)],
        [Block("text", "Rooms:"), Block("table", "", rooms, area)],
        name="scan.pdf",
        data=two_scans(),
    )
    blocks = conn.execute(
        "select page_no, position, image_key from blocks where document_id = %s "
        "order by page_no, position",
        (document_id,),
    ).fetchall()
    folder = f"documents/{document_id}"
    assert blocks == [
        (1, 1, None),
        (1, 2, f"{folder}/page-1-block-2.png"),
        (2, 1, None),
        (2, 2, f"{folder}/page-2-block-2.png"),
    ]
    pieces = conn.execute(
        "select c.page_no, b.page_no, b.position, c.text from chunks c "
        "join blocks b on b.id = c.block_id where c.document_id = %s order by c.id",
        (document_id,),
    ).fetchall()
    assert pieces == [
        (1, 1, 2, "Notice\n\nService: Slot; Fee: Rs 290."),
        (2, 2, 2, "Notice\n\nRoom: A101; Seats: 48."),
    ]


def test_an_image_without_a_caption_takes_the_heading_as_its_title(conn, parts):
    document_id = upload(conn, parts, [Block("heading", "Hall map"), Block("image", "")])
    title = "select title from blocks where document_id = %s and kind = 'image'"
    assert conn.execute(title, (document_id,)).fetchone() == ("Hall map",)


def test_the_text_of_a_block_keeps_its_lines(conn, parts):
    document_id = upload(conn, parts, [Block("text", "- Phone\n- Notes")])
    text = conn.execute("select text from blocks where document_id = %s", (document_id,))
    assert text.fetchone() == ("- Phone\n- Notes",)


def test_a_page_that_cannot_be_read_leaves_no_files_of_the_pages_before(conn, parts):
    before = conn.execute("select count(*) from documents").fetchone()
    with pytest.raises(AssertionError, match="no fake scan page left"):
        upload(
            conn,
            parts,
            [Block("table", "", DATES, (100, 200, 500, 300))],
            name="scan.pdf",
            data=two_scans(),
        )
    assert parts.file_store.files == {}
    assert conn.execute("select count(*) from documents").fetchone() == before


def test_a_page_with_only_an_image_is_kept_without_pieces(conn, parts):
    document_id = upload(conn, parts, [Block("image", "", area=(0, 0, 1000, 1000))])
    count = "select count(*) from {} where document_id = %s"
    assert conn.execute(count.format("blocks"), (document_id,)).fetchone() == (1,)
    assert conn.execute(count.format("chunks"), (document_id,)).fetchone() == (0,)


def test_a_crop_that_cannot_be_written_leaves_no_rows(conn, parts):
    class NoCrops(InMemoryFileStore):
        def save(self, key, data):
            if "block" in key:
                raise OSError("no space left")
            super().save(key, data)

    count = "select (select count(*) from documents), (select count(*) from blocks)"
    before = conn.execute(count).fetchone()
    broken = replace(parts, file_store=NoCrops())
    with pytest.raises(OSError, match="no space left"):
        upload(conn, broken, [Block("table", "", DATES, (100, 200, 500, 300))])
    assert conn.execute(count).fetchone() == before


def test_blocks_go_with_their_document_and_a_piece_outlives_its_block(conn, parts):
    document_id = upload(conn, parts, [Block("table", "", DATES)])
    conn.execute("delete from blocks where document_id = %s", (document_id,))
    left = conn.execute("select block_id from chunks where document_id = %s", (document_id,))
    assert left.fetchall() == [(None,)]
    other = upload(conn, parts, [Block("table", "", DATES)])
    conn.execute("delete from documents where id = %s", (other,))
    count = conn.execute("select count(*) from blocks where document_id = %s", (other,))
    assert count.fetchone() == (0,)


def test_only_known_kinds_are_kept_and_a_place_is_used_once(conn, parts):
    document_id = upload(conn, parts, [Block("text", "Dates:")])
    insert = "insert into blocks (document_id, page_no, position, kind) values (%s, 1, %s, %s)"
    with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
        conn.execute(insert, (document_id, 2, "drawing"))
    with pytest.raises(psycopg.errors.UniqueViolation), conn.transaction():
        conn.execute(insert, (document_id, 1, "text"))


def text_pdf(*lines):
    out = io.BytesIO()
    pdf = canvas.Canvas(out, pagesize=(500, 700))
    for i, line in enumerate(lines):
        for x, word in zip((60, 160, 260, 420), line, strict=False):
            pdf.drawString(x, 600 - 30 * i, word)
    pdf.save()
    return out.getvalue()


def test_a_text_pdf_is_kept_like_a_scan_with_the_letters_of_the_pdf(conn, parts):
    data = text_pdf(
        ("Supplementary", "dates"),
        ("Date", "Code", "Fee"),
        ("12-01-2027", "BXX501", "500", "Draft"),
        ("", "BXX503", "750"),
    )
    rows = [["Date", "Code", "Fee"], ["12-01-2027", "BXX5O1", "500"], ["", "BXX503", "750"]]
    area = (100, 160, 700, 300)
    blocks = [
        Block("heading", "Supplementary dates", area=(100, 110, 700, 150)),
        Block("table", "", table(rows), area),
    ]
    document_id = upload(conn, parts, blocks, name="dates.pdf", data=data)
    kept = conn.execute(
        "select kind, title, content, image_key from blocks where document_id = %s "
        "order by position",
        (document_id,),
    ).fetchall()
    assert [row[0] for row in kept] == ["heading", "table", "text"]
    assert kept[1][1] == "Supplementary dates"
    rows[1][1] = "BXX501"
    assert from_json(kept[1][2]) == table(rows)
    assert kept[1][3] == f"documents/{document_id}/page-1-block-2.png"
    assert kept[1][3] in parts.file_store.files
    pieces = conn.execute("select text from chunks where document_id = %s", (document_id,))
    assert "Draft" in pieces.fetchall()[0][0]


@pytest.mark.parametrize(
    "read", [[], [Block("text", "Read badly.")], [Block("table", "", table([["A"], ["1"]]))]]
)
def test_a_text_pdf_falls_back_to_its_own_text(conn, parts, read):
    data = text_pdf(("Late", "fee"), ("Pay", "before", "Friday."), ("Bring", "your", "card."))
    document_id = upload(conn, parts, read, name="notice.pdf", data=data)
    blocks = conn.execute(
        "select kind, text, area, content from blocks where document_id = %s order by position",
        (document_id,),
    ).fetchall()
    assert blocks == [
        ("heading", "Late fee", None, None),
        ("text", "Pay before Friday. Bring your card.", None, None),
    ]
    pieces = conn.execute(
        "select text, block_id from chunks where document_id = %s", (document_id,)
    )
    assert pieces.fetchall() == [("Notice\nLate fee\n\nPay before Friday. Bring your card.", None)]


def test_a_text_page_with_one_block_without_an_area_falls_back(conn, parts):
    data = text_pdf(("Late", "fee"), ("Pay", "before", "Friday."), ("Bring", "your", "card."))
    read = [Block("text", "Pay.", area=(0, 0, 1000, 1000)), Block("text", "Bring.")]
    document_id = upload(conn, parts, read, name="notice.pdf", data=data)
    count = conn.execute("select count(*) from blocks where document_id = %s", (document_id,))
    assert count.fetchone() == (2,)
    first = conn.execute(
        "select text from blocks where document_id = %s and position = 1", (document_id,)
    )
    assert first.fetchone() == ("Late fee",)


def test_only_a_timetable_grid_is_kept_as_a_grid(conn, parts):
    grid = [["Date", "V Semester"], ["Date", "2.00 pm"], ["12-01-2027", "BXX501"]]
    blocks = [
        Block("table", "", table(grid, 2)),
        Block("table", "", replace(DATES, grid=True)),
        Block("chart", "", table(grid, 2)),
    ]
    document_id = upload(conn, parts, blocks)
    rows = conn.execute(
        "select content from blocks where document_id = %s order by position", (document_id,)
    ).fetchall()
    assert [from_json(row[0]) for row in rows] == [
        table(grid, 2, grid=True),
        DATES,
        table(grid, 2),
    ]
