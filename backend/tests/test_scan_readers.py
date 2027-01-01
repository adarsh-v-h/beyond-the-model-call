import platform
import subprocess
import sys
import threading

import cv2
import numpy as np
import pytest
from PIL import Image

from app.adapters.fakes import FakeScanReader
from app.adapters.paddle_reader import PaddleOcrReader, _crop
from app.adapters.ports import Block, TextBox
from app.adapters.scan_reader import RapidOcrReader, to_blocks
from app.parts import build_parts
from app.settings import PROJECT_DIR
from tests.grids import table


def ruled_page():
    image = np.full((320, 480, 3), 255, dtype=np.uint8)
    for y in (40, 100, 160, 220):
        cv2.line(image, (40, y), (440, y), (0, 0, 0), 2)
    for x in (40, 240, 440):
        cv2.line(image, (x, 40), (x, 220), (0, 0, 0), 2)
    return image


def test_rapidocr_words_in_a_ruled_table_become_a_table_block():
    boxes = [
        TextBox("Service", 60, 55, 200, 85),
        TextBox("Fee", 260, 55, 420, 85),
        TextBox("Slot change", 60, 115, 200, 145),
        TextBox("Rs 175", 260, 115, 420, 145),
        TextBox("Duplicate card", 60, 175, 200, 205),
        TextBox("Rs 85", 260, 175, 420, 205),
    ]
    rows = [["Service", "Fee"], ["Slot change", "Rs 175"], ["Duplicate card", "Rs 85"]]
    assert to_blocks(ruled_page(), boxes) == [Block("table", "", table(rows))]


def test_rapidocr_words_without_a_table_become_text_in_reading_order():
    page = np.full((200, 400, 3), 255, dtype=np.uint8)
    boxes = [
        TextBox("Apply within 7 days.", 10, 40, 200, 60),
        TextBox("are out.", 120, 11, 200, 30),
        TextBox("Results", 10, 10, 100, 30),
    ]
    assert to_blocks(page, boxes) == [Block("text", "Results are out. Apply within 7 days.")]


def test_rapidocr_text_keeps_its_headings():
    page = np.full((300, 400, 3), 255, dtype=np.uint8)
    lines = [
        "Sample notice for students.",
        "Late fee",
        "Pay Rs 500 before",
        "5 January.",
        "Refunds",
        "No fee is returned.",
    ]
    boxes = [TextBox(line, 10, 10 + i * 30, 300, 30 + i * 30) for i, line in enumerate(lines)]
    assert to_blocks(page, boxes) == [
        Block("text", "Sample notice for students."),
        Block("heading", "Late fee"),
        Block("text", "Pay Rs 500 before 5 January."),
        Block("heading", "Refunds"),
        Block("text", "No fee is returned."),
    ]


def test_rapidocr_gives_nothing_for_a_page_without_words():
    assert to_blocks(np.full((200, 400, 3), 255, dtype=np.uint8), []) == []
    assert to_blocks(ruled_page(), []) == []


@pytest.mark.parametrize(
    ("system", "machine", "reader"),
    [
        ("Darwin", "arm64", PaddleOcrReader),
        ("Darwin", "x86_64", RapidOcrReader),
        ("Linux", "x86_64", RapidOcrReader),
        ("Linux", "arm64", RapidOcrReader),
        ("Windows", "AMD64", RapidOcrReader),
    ],
)
def test_the_scan_reader_fits_the_machine(settings, monkeypatch, system, machine, reader):
    monkeypatch.setattr(platform, "system", lambda: system)
    monkeypatch.setattr(platform, "machine", lambda: machine)
    assert isinstance(build_parts(settings, fake=False).scan_reader, reader)


def test_paddle_reader_loads_nothing_until_used(tmp_path, monkeypatch):
    loads = []
    monkeypatch.setattr(PaddleOcrReader, "_load", lambda reader: loads.append(reader))
    PaddleOcrReader(tmp_path)
    assert loads == []
    assert list(tmp_path.iterdir()) == []


def test_the_app_starts_without_the_apple_only_library():
    code = (
        "import sys, app.parts; "
        "sys.exit(any(name.split('.')[0].startswith('mlx') for name in sys.modules))"
    )
    run = subprocess.run([sys.executable, "-c", code], cwd=PROJECT_DIR / "backend", check=False)
    assert run.returncode == 0


def test_the_fake_parts_do_not_get_a_real_scan_reader(settings):
    assert isinstance(build_parts(settings, fake=True).scan_reader, FakeScanReader)


def test_paddle_reader_works_in_one_thread_for_every_caller(tmp_path, monkeypatch):
    reader = PaddleOcrReader(tmp_path)
    threads = []

    def read(image):
        threads.append(threading.get_ident())
        return [Block("text", str(image[0, 0, 0]))]

    monkeypatch.setattr(reader, "_read", read)
    found = {}

    def call(value):
        image = np.full((2, 2, 3), value, dtype=np.uint8)
        found[value] = reader.read(image)[0].text

    callers = [threading.Thread(target=call, args=(value,)) for value in range(5)]
    for caller in callers:
        caller.start()
    for caller in callers:
        caller.join()
    assert found == {value: str(value) for value in range(5)}
    assert len(set(threads)) == 1
    assert threads[0] != threading.get_ident()


def test_a_fault_in_the_paddle_thread_reaches_the_caller(tmp_path, monkeypatch):
    reader = PaddleOcrReader(tmp_path)

    def broken(image):
        raise OSError("no model")

    monkeypatch.setattr(reader, "_read", broken)
    with pytest.raises(OSError, match="no model"):
        reader.read(np.zeros((2, 2, 3), dtype=np.uint8))


class StubLayout:
    def detect(self, page, conf, img_size):
        return [
            {"label": "text", "bbox": [500, 100, 900, 300], "score": 0.9, "reading_order": 1},
            {"label": "doc_title", "bbox": [0, 0, 100, 1000], "score": 0.8, "reading_order": 2},
        ]


def test_paddle_regions_come_in_reading_order_with_their_place_on_the_page(tmp_path):
    reader = PaddleOcrReader(tmp_path)
    reader._layout = StubLayout()
    image = np.zeros((200, 400, 3), dtype=np.uint8)
    image[110, 50] = 255
    page = Image.fromarray(image)
    text, title = reader._find_regions(page)
    assert (text.label, title.label) == ("text", "doc_title")
    assert text.box == (100, 500, 300, 900)
    assert _crop(page, title).size == (400, 28)
    part = _crop(page, text)
    assert part.size == (96, 96)
    assert part.getpixel((18, 18)) == (255, 255, 255)


class PageOfParts:
    def detect(self, page, conf, img_size):
        found = [
            ("paragraph_title", [20.4, 100.6, 80, 900]),
            ("table", [100, 100, 450, 900]),
            ("table", [500, 100, 900, 900]),
            ("number", [950, 400, 980, 600]),
            ("image", [910, 100, 940, 200]),
        ]
        return [
            {"label": label, "bbox": box, "score": 0.9, "reading_order": order}
            for order, (label, box) in enumerate(found)
        ]


def test_paddle_blocks_carry_their_area_and_whether_their_table_has_lines(tmp_path, monkeypatch):
    reader = PaddleOcrReader(tmp_path)
    reader._layout = PageOfParts()
    rows = "<fcel>Room<fcel>Seats<nl>" + "<fcel>A101<fcel>48<nl>" * 2
    said = {"paragraph_title": "Rooms", "table": rows, "number": "3", "image": ""}
    monkeypatch.setattr(reader, "_read_region", lambda page, region: said[region.label])
    page = np.full((1000, 1000, 3), 255, dtype=np.uint8)
    for y in range(110, 450, 66):
        cv2.line(page, (110, y), (890, y), (0, 0, 0), 2)
    for y in (600, 700, 800):
        cv2.line(page, (110, y), (890, y), (0, 0, 0), 2)
    heading, ruled, plain, image = reader.read(page)
    assert (heading.kind, heading.area) == ("heading", (101, 20, 900, 80))
    assert (ruled.area, ruled.table.lined) == ((100, 100, 900, 450), True)
    assert (plain.area, plain.table.lined) == ((100, 500, 900, 900), False)
    assert ruled.table.filled() == plain.table.filled()
    assert (image.kind, image.area) == ("image", (100, 910, 200, 940))


@pytest.mark.model
@pytest.mark.skipif(
    (platform.system(), platform.machine()) != ("Darwin", "arm64"), reason="needs Apple silicon"
)
def test_the_real_paddle_reader_reads_a_heading_and_a_table(settings):
    page = np.full((1400, 1000, 3), 255, dtype=np.uint8)
    font = cv2.FONT_HERSHEY_DUPLEX
    cv2.putText(page, "Fees for the laboratory", (90, 140), font, 1.6, (0, 0, 0), 3)
    cv2.putText(
        page, "Pay all fees online before the last date.", (90, 220), font, 0.9, (0, 0, 0), 2
    )
    cells = [["Service", "Fee"], ["Slot change", "Rs 175"], ["Duplicate card", "Rs 85"]]
    for i, row in enumerate(cells):
        for j, cell in enumerate(row):
            left, top = 90 + j * 400, 300 + i * 80
            cv2.rectangle(page, (left, top), (left + 400, top + 80), (0, 0, 0), 2)
            cv2.putText(page, cell, (left + 20, top + 50), font, 1, (0, 0, 0), 2)
    blocks = build_parts(settings, fake=False).scan_reader.read(page)
    assert [b.kind for b in blocks] == ["heading", "text", "table"]
    assert "Fees for the laboratory" in [b.text for b in blocks if b.kind == "heading"]
    assert [b.table.filled() for b in blocks if b.kind == "table"] == [cells]
    assert all(b.table.lined for b in blocks if b.kind == "table")
    left, top, right, bottom = next(b.area for b in blocks if b.kind == "table")
    assert abs(left - 90) <= 15 and abs(right - 890) <= 15
    assert abs(top - 214) <= 15 and abs(bottom - 386) <= 15
