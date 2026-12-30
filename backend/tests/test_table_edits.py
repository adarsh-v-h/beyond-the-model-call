from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace

import numpy as np
import pytest
from fastapi.testclient import TestClient
from test_blocks import one_scan, pixels, two_scans
from test_demo_scripts import category_samples
from test_events import log

from app.adapters.fakes import FakeEmbedder, FakeScanReader
from app.adapters.ports import Block, Cell, Table
from app.config import load_config
from app.documents.checks import reason, to_check
from app.main import create_app
from app.parts import build_parts
from tests.grids import table

__all__ = ["category_samples"]

AREA = (100, 200, 500, 300)
LIST = Table(
    1,
    4,
    3,
    (
        Cell(0, 0, "Date"),
        Cell(0, 1, "Code"),
        Cell(0, 2, "Fee"),
        Cell(1, 0, "12-01-2027", rows=2),
        Cell(1, 1, "BXX501"),
        Cell(1, 2, "500"),
        Cell(2, 1, "BXX502"),
        Cell(2, 2, "600", unsure=True),
        Cell(3, 0, ""),
        Cell(3, 1, "BXX503"),
        Cell(3, 2, "700"),
    ),
)
GRID = table(
    [
        ["Day", "2022 scheme III semester", "2022 scheme V semester"],
        ["Date", "9.30 am", "2.00 pm"],
        ["12-01-2027", "", "BXX501"],
        ["13-01-2027", "", "BXX502"],
    ],
    header_rows=2,
)
LONG_ROW = "word " * 48 + "end"
LONG = table([["Room", "Note"], *[[f"R{i}", LONG_ROW] for i in range(8)]])


class CountingEmbedder(FakeEmbedder):
    def __init__(self):
        self.asked = []

    def embed_passages(self, texts):
        self.asked.append(list(texts))
        return super().embed_passages(texts)


class Admin:
    def __init__(self, client, embedder):
        self.client = client
        self.embedder = embedder
        self.id = None

    def upload(self, name="scan.png", data=None):
        r = self.client.post(
            "/api/admin/documents",
            data={
                "title": "Notice",
                "issued_on": "2026-12-01",
                "scheme": "2022",
                "semester": "5",
            },
            files={"file": (name, data or one_scan(), "application/octet-stream")},
        )
        assert r.status_code == 201
        self.id = r.json()["id"]
        self.embedder.asked.clear()

    def document(self):
        return self.client.get(f"/api/admin/documents/{self.id}").json()

    def block(self, index=0):
        return self.document()["blocks"][index]

    def pieces(self):
        return self.document()["pieces"]

    def texts(self):
        return [piece["text"].split("\n\n", 1)[-1] for piece in self.pieces()]

    def edit(self, *edits, block=None):
        block = self.block()["id"] if block is None else block
        return self.client.patch(f"/api/admin/blocks/{block}", json={"edits": list(edits)})

    def label(self, piece, **values):
        body = {"branch": "all", "category": "Exam day", **values}
        r = self.client.patch(f"/api/admin/chunks/{piece}", json=body)
        assert r.status_code == 200

    def approve(self, action="add", target=None):
        for piece in self.pieces():
            missing = {
                key: value
                for key, value in {
                    "scheme": "2022",
                    "semester": "5",
                    "branch": "all",
                    "category": "Exam day",
                }.items()
                if piece[key] is None
            }
            if missing:
                self.client.patch(f"/api/admin/chunks/{piece['id']}", json=missing)
        actions = [
            {"chunk_id": piece["id"], "action": action, "target_id": target}
            for piece in self.pieces()
        ]
        return self.client.post(
            f"/api/admin/documents/{self.id}/approve", json={"actions": actions}
        )


@pytest.fixture
def admin(settings, pool):
    with _clients(settings, pool) as make:
        yield make


@contextmanager
def _clients(settings, pool):
    opened = []

    def make(*pages, **upload):
        embedder = CountingEmbedder()
        parts = replace(
            build_parts(settings, fake=True),
            scan_reader=FakeScanReader([list(blocks) for blocks in pages]),
            embedder=embedder,
        )
        client = TestClient(create_app(parts=parts, pool=pool, config=load_config()))
        client.__enter__()
        opened.append(client)
        one = Admin(client, embedder)
        one.upload(**upload)
        return one

    yield make
    for client in opened:
        client.__exit__(None, None, None)


def of(value, area=AREA):
    return Block("table", "", value, area)


def cell(block, row, column):
    return next(c for c in block["table"]["cells"] if (c["row"], c["column"]) == (row, column))


@pytest.mark.parametrize(
    ("one", "whole", "wanted"),
    [
        (Cell(1, 0, "5"), {}, None),
        (Cell(1, 0, ""), {}, "empty"),
        (Cell(1, 0, " \n"), {}, "empty"),
        (Cell(1, 1, ""), {}, "empty"),
        (Cell(0, 0, ""), {}, None),
        (Cell(0, 0, "Date", unsure=True), {}, None),
        (Cell(0, 0, "Date", columns=2), {"lined": False}, None),
        (Cell(1, 0, "", checked=True), {}, None),
        (Cell(1, 0, "5", checked=True, unsure=True), {}, None),
        (Cell(1, 0, "5", rows=2, checked=True), {"lined": False}, None),
        (Cell(1, 0, "5", unsure=True), {}, "unsure"),
        (Cell(1, 0, "", unsure=True), {}, "unsure"),
        (Cell(1, 0, "5", rows=2, unsure=True), {"lined": False}, "unsure"),
        (Cell(1, 0, "", rows=2), {"lined": False}, "empty"),
        (Cell(1, 0, "5", rows=2), {"lined": False}, "joined"),
        (Cell(1, 0, "5", columns=2), {"lined": False}, "joined"),
        (Cell(1, 0, "5", rows=2), {}, None),
        (Cell(1, 0, "5"), {"lined": False}, None),
        (Cell(2, 0, ""), {"grid": True}, "empty"),
        (Cell(2, 1, ""), {"grid": True}, None),
        (Cell(2, 1, "5", unsure=True), {"grid": True}, "unsure"),
        (Cell(2, 1, "5", rows=2), {"grid": True, "lined": False}, "joined"),
        (Cell(2, 1, "", rows=2), {"grid": True, "lined": False}, None),
    ],
)
def test_the_reason_to_check_a_cell(one, whole, wanted):
    assert reason(one, Table(1, 4, 2, (one,), **whole)) == wanted


def test_the_number_of_cells_to_check():
    assert to_check(LIST) == 2
    assert to_check(None) == 0
    assert to_check(table([["Fee"], ["5"]])) == 0


def test_the_list_counts_the_cells_to_check_and_the_pieces(admin):
    one = admin(
        [Block("text", "Rooms."), of(LONG), of(LIST)], [of(LIST)], name="a.pdf", data=two_scans()
    )
    row = next(r for r in one.client.get("/api/admin/documents").json() if r["id"] == one.id)
    assert row["to_check"] == 4
    assert row["pieces"] == len(one.pieces()) == 5
    plain = admin([Block("text", "Rooms.")])
    row = next(r for r in plain.client.get("/api/admin/documents").json() if r["id"] == plain.id)
    assert (row["to_check"], row["pieces"]) == (0, 1)


def test_a_document_without_blocks_has_nothing_to_check(admin, pool):
    one = admin([Block("text", "Rooms.")])
    with pool.connection() as c:
        c.execute("delete from blocks where document_id = %s", (one.id,))
        c.commit()
    row = next(r for r in one.client.get("/api/admin/documents").json() if r["id"] == one.id)
    assert (row["to_check"], row["pieces"]) == (0, 1)
    assert one.document()["blocks"] == []


def test_the_document_holds_its_tables_charts_and_images(admin):
    chart = Block("chart", "", table([["Year", "Passed"], ["2024", ""]]))
    one = admin(
        [Block("heading", "Dates"), Block("text", "All dates are final."), of(LIST), chart],
        [Block("image", "", area=AREA), Block("text", "End of it.")],
        name="a.pdf",
        data=two_scans(),
    )
    document = one.document()
    blocks = document["blocks"]
    assert [(b["page_no"], b["position"], b["kind"]) for b in blocks] == [
        (1, 3, "table"),
        (1, 4, "chart"),
        (2, 1, "image"),
    ]
    first, second, third = blocks
    assert set(first) == {
        "id",
        "page_no",
        "position",
        "kind",
        "title",
        "area",
        "has_image",
        "to_check",
        "table",
    }
    assert (first["title"], first["area"], first["has_image"]) == ("Dates", list(AREA), True)
    assert (second["area"], second["has_image"], second["to_check"]) == (None, False, 1)
    assert (third["table"], third["has_image"], third["to_check"]) == (None, True, 0)
    whole = first["table"]
    assert set(whole) == {"header_rows", "rows", "columns", "grid", "cells"}
    assert (whole["header_rows"], whole["rows"], whole["columns"]) == (1, 4, 3)
    assert whole["grid"] is False
    assert cell(first, 1, 0) == {
        "row": 1,
        "column": 0,
        "rows": 2,
        "columns": 1,
        "text": "12-01-2027",
        "read": None,
        "checked": False,
        "check": None,
    }
    assert cell(first, 3, 0)["check"] == "empty"
    assert cell(first, 2, 2)["check"] == "unsure"
    owners = {piece["text"].split("\n")[-1][:5]: piece["block_id"] for piece in document["pieces"]}
    assert owners["All d"] is None
    assert owners["Date:"] == first["id"]
    assert owners["Year:"] == second["id"]
    assert owners["End o"] is None


def test_the_picture_of_a_block(admin):
    one = admin([of(LIST), of(LIST, area=None), of(LIST, area=(0, 0, 100, 100))])
    first, second, third = one.document()["blocks"]
    r = one.client.get(f"/api/admin/blocks/{first['id']}/image")
    assert (r.status_code, r.headers["content-type"]) == (200, "image/png")
    assert pixels(r.content).shape == (156, 416, 3)
    r = one.client.get(f"/api/admin/blocks/{third['id']}/image")
    assert pixels(r.content).shape == (148, 108, 3)
    r = one.client.get(f"/api/admin/blocks/{second['id']}/image")
    assert (r.status_code, r.json()) == (404, {"detail": "image not found"})
    r = one.client.get("/api/admin/blocks/999999/image")
    assert (r.status_code, r.json()) == (404, {"detail": "block not found"})


def test_a_typed_value_is_stored_and_reaches_the_search_text(admin, pool):
    one = admin([of(LIST)])
    before = one.pieces()[0]
    assert "Date: not given; Code: BXX503; Fee: 700." in before["text"]
    r = one.edit({"row": 3, "column": 0, "text": "  14-01-2027\n Thursday "})
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"block", "pieces"}
    assert body["block"] == one.block()
    assert body["pieces"] == one.pieces()
    changed = cell(body["block"], 3, 0)
    assert (changed["text"], changed["read"], changed["checked"], changed["check"]) == (
        "14-01-2027 Thursday",
        "",
        True,
        None,
    )
    assert body["block"]["to_check"] == 1
    piece = body["pieces"][0]
    assert piece["id"] == before["id"]
    assert "Date: 14-01-2027 Thursday; Code: BXX503; Fee: 700." in piece["text"]
    assert "not given" not in piece["text"]
    assert one.embedder.asked == [[piece["text"]]]
    with pool.connection() as c:
        vector, model = c.execute(
            "select embedding, embedding_model from chunks where id = %s", (piece["id"],)
        ).fetchone()
    assert np.allclose(vector.to_numpy(), FakeEmbedder().embed_passages([piece["text"]])[0])
    assert model == "fake-embedder"


def test_a_joined_cell_changes_every_row_it_covers(admin):
    one = admin([of(LIST)])
    assert one.edit({"row": 1, "column": 0, "text": "19-01-2027"}).status_code == 200
    assert one.texts()[0].count("Date: 19-01-2027;") == 2
    assert cell(one.block(), 1, 0)["rows"] == 2


def test_the_first_reading_is_kept_until_it_comes_back(admin):
    one = admin([of(LIST)])
    for text, read in (("650", "600"), ("660", "600"), ("600", None), ("600", None)):
        assert one.edit({"row": 2, "column": 2, "text": text}).status_code == 200
        now = cell(one.block(), 2, 2)
        assert (now["text"], now["read"], now["checked"]) == (text, read, True)
    assert one.edit({"row": 2, "column": 2, "text": "650"}).status_code == 200
    assert one.edit({"row": 2, "column": 2, "text": "650"}).status_code == 200
    assert cell(one.block(), 2, 2)["read"] == "600"


def test_typing_the_same_text_only_marks_the_cell_as_checked(admin):
    one = admin([of(LIST)])
    before = one.pieces()
    assert one.edit({"row": 1, "column": 2, "text": "500"}).status_code == 200
    now = cell(one.block(), 1, 2)
    assert (now["text"], now["read"], now["checked"]) == ("500", None, True)
    assert one.pieces() == before


def test_a_split_cell_keeps_its_first_reading_and_must_be_checked_again(admin):
    one = admin([of(LIST)])
    r = one.edit(
        {"row": 1, "column": 0, "text": "19-01-2027"}, {"row": 1, "column": 0, "split": True}
    )
    first, second = cell(r.json()["block"], 1, 0), cell(r.json()["block"], 2, 0)
    assert (first["text"], first["read"], first["checked"]) == ("19-01-2027", "12-01-2027", False)
    assert (second["text"], second["read"], second["checked"]) == ("", None, False)


def test_a_value_can_be_emptied(admin):
    one = admin([of(LIST)])
    assert one.edit({"row": 1, "column": 2, "text": "  "}).status_code == 200
    now = cell(one.block(), 1, 2)
    assert (now["text"], now["read"], now["check"]) == ("", "500", None)
    assert "Code: BXX501; Fee: not given." in one.texts()[0]


def test_a_checked_cell_changes_no_text(admin):
    one = admin([of(LIST)])
    before = one.pieces()
    r = one.edit({"row": 3, "column": 0, "checked": True}, {"row": 2, "column": 2, "checked": True})
    assert r.status_code == 200
    assert r.json()["block"]["to_check"] == 0
    now = cell(r.json()["block"], 3, 0)
    assert (now["text"], now["read"], now["checked"], now["check"]) == ("", None, True, None)
    assert one.pieces() == before
    assert [texts for texts in one.embedder.asked if texts] == []


def test_a_wrongly_joined_cell_is_split(admin):
    wide = Table(
        1,
        3,
        3,
        (
            Cell(0, 0, "Date"),
            Cell(0, 1, "Time"),
            Cell(0, 2, "Code"),
            Cell(1, 0, "12-01-2027", rows=2, columns=2, unsure=True),
            Cell(1, 2, "BXX501"),
            Cell(2, 2, "BXX502"),
        ),
        lined=False,
    )
    one = admin([of(wide)])
    assert one.block()["to_check"] == 1
    r = one.edit({"row": 1, "column": 0, "split": True})
    assert r.status_code == 200
    block = r.json()["block"]
    assert len(block["table"]["cells"]) == 9
    marks = {
        place: (c["rows"], c["columns"], c["text"], c["checked"], c["check"])
        for place in ((1, 0), (1, 1), (2, 0), (2, 1))
        for c in [cell(block, *place)]
    }
    assert marks == {
        (1, 0): (1, 1, "12-01-2027", False, "unsure"),
        (1, 1): (1, 1, "", False, "empty"),
        (2, 0): (1, 1, "", False, "empty"),
        (2, 1): (1, 1, "", False, "empty"),
    }
    assert block["to_check"] == 4
    assert one.texts() == [
        "Date: 12-01-2027; Time: not given; Code: BXX501.\n\n"
        "Date: not given; Time: not given; Code: BXX502."
    ]


def test_edits_run_in_order_on_the_result_before(admin):
    one = admin([of(LIST)])
    r = one.edit(
        {"row": 1, "column": 0, "split": True},
        {"row": 2, "column": 0, "text": "13-01-2027"},
        {"row": 3, "column": 0, "checked": True},
    )
    assert r.status_code == 200
    assert "Date: 13-01-2027; Code: BXX502" in one.texts()[0]
    assert one.block()["to_check"] == 1


@pytest.mark.parametrize(
    "edits",
    [
        [],
        [{"row": 3, "column": 0}],
        [{"row": 3, "column": 0, "text": "a", "checked": True}],
        [{"row": 3, "column": 0, "checked": True, "split": True}],
        [{"row": 3, "column": 0, "checked": False}],
        [{"row": 3, "column": 0, "split": False}],
        [{"row": 3, "column": 0, "text": None}],
        [{"row": 3, "column": 0, "text": "a", "colour": "red"}],
        [{"row": -1, "column": 0, "text": "a"}],
        [{"row": 3, "text": "a"}],
        [{"row": 3, "column": 0, "text": "a" * 501}],
        [{"row": 3, "column": 0, "text": "a\x00b"}],
        [{"row": 3, "column": 0, "text": "a"}] * 501,
    ],
)
def test_a_body_that_is_not_an_edit_is_refused(admin, pool, edits):
    one = admin([of(LIST)])
    before = one.block()
    assert one.edit(*edits).status_code == 422
    assert one.block() == before
    assert log(pool, "table.edit", before["id"]) == []


def test_the_longest_text_and_the_most_edits_are_accepted(admin):
    one = admin([of(LIST)])
    assert one.edit({"row": 3, "column": 0, "text": f" {'a' * 500}  "}).status_code == 200
    assert cell(one.block(), 3, 0)["text"] == "a" * 500
    assert one.edit(*[{"row": 3, "column": 0, "text": "b"}] * 500).status_code == 200


@pytest.mark.parametrize(
    ("edit", "detail"),
    [
        ({"row": 2, "column": 0, "text": "a"}, "no cell starts at row 2, column 0"),
        ({"row": 9, "column": 1, "checked": True}, "no cell starts at row 9, column 1"),
        ({"row": 3, "column": 0, "split": True}, "the cell at row 3, column 0 is not joined"),
    ],
)
def test_one_wrong_edit_saves_none_and_is_logged(admin, pool, edit, detail):
    one = admin([of(LIST)])
    before = one.document()
    r = one.edit({"row": 1, "column": 1, "text": "BXX599"}, edit)
    assert (r.status_code, r.json()) == (422, {"detail": detail})
    assert one.document() == before
    block = before["blocks"][0]["id"]
    assert log(pool, "table.edit", block) == [
        ("failure", "admin", "block", block, {"reason": detail})
    ]


def test_only_a_table_of_a_waiting_document_can_be_edited(admin):
    one = admin([of(LIST), Block("image", "", area=AREA)])
    change = {"row": 3, "column": 0, "text": "14-01-2027"}
    r = one.edit(change, block=999999)
    assert (r.status_code, r.json()) == (404, {"detail": "block not found"})
    r = one.edit(change, block=one.block(1)["id"])
    assert (r.status_code, r.json()) == (
        422,
        {"detail": "only a table or a chart can be edited"},
    )
    assert one.approve().status_code == 200
    r = one.edit(change)
    assert (r.status_code, r.json()) == (409, {"detail": "document is not pending"})
    assert one.edit(change, block=one.block(1)["id"]).status_code == 422
    r = one.client.patch(f"/api/admin/chunks/{one.pieces()[0]['id']}", json={"text": "Free."})
    assert r.json() == {"detail": "only pending pieces can be edited"}
    assert one.client.post(f"/api/admin/documents/{one.id}/withdraw").status_code == 200
    assert one.edit(change).status_code == 409
    assert one.client.post(f"/api/admin/documents/{one.id}/restore").status_code == 200
    assert one.edit(change).status_code == 200
    assert "Date: 14-01-2027; Code: BXX503" in one.texts()[0]
    assert one.approve().status_code == 200


def test_a_chart_can_be_edited(admin):
    one = admin([Block("chart", "", table([["Year", "Passed"], ["2024", ""]]))])
    assert one.edit({"row": 1, "column": 1, "text": "78%"}).status_code == 200
    assert one.texts() == ["Year: 2024; Passed: 78%."]


def test_a_chart_never_becomes_a_grid(admin):
    one = admin([Block("chart", "", GRID)])
    r = one.edit({"row": 2, "column": 1, "text": "BXX301"})
    assert r.json()["block"]["table"]["grid"] is False
    assert one.texts()[0].startswith("Day, Date: 12-01-2027; ")


def test_labels_the_admin_chose_stay_after_an_edit(admin, pool):
    one = admin([of(LIST)])
    piece = one.pieces()[0]["id"]
    one.label(piece, scheme="2021", semester="7", branch="CS", valid_until="2099-01-31")
    r = one.edit({"row": 3, "column": 0, "text": "14-01-2027"})
    now = r.json()["pieces"][0]
    assert (now["id"], now["scheme"], now["semester"], now["branch"], now["category"]) == (
        piece,
        "2021",
        "7",
        "CS",
        "Exam day",
    )
    with pool.connection() as c:
        until = c.execute("select valid_until from chunks where id = %s", (piece,)).fetchone()[0]
    assert until.year == 2099


def test_a_longer_table_gets_one_more_piece_with_the_labels_of_the_last(admin, pool):
    one = admin([of(LONG), Block("text", "Rooms.")])
    before = [p for p in one.pieces() if p["block_id"]]
    assert len(before) == 2
    one.label(before[1]["id"], branch="CS", semester="7", valid_until="2099-01-31")
    longer = " ".join(["more"] * 99)
    edits = [{"row": row, "column": 0, "text": longer} for row in range(1, 9)]
    r = one.edit(*edits)
    assert r.status_code == 200
    after = [p for p in one.pieces() if p["block_id"]]
    assert len(after) > 2
    assert r.json()["pieces"] == after
    assert len(one.embedder.asked) == 1
    assert [p["id"] for p in after[:2]] == [p["id"] for p in before]
    assert (after[0]["semester"], after[1]["semester"]) == ("5", "7")
    for added in after[2:]:
        assert (added["semester"], added["branch"], added["category"], added["status"]) == (
            "7",
            "CS",
            "Exam day",
            "pending",
        )
        assert (added["page_no"], added["block_id"]) == (1, before[0]["block_id"])
    with pool.connection() as c:
        until = c.execute(
            "select valid_until from chunks where id = %s", (after[-1]["id"],)
        ).fetchone()[0]
    assert until.year == 2099
    back = [{"row": row, "column": 0, "text": f"R{row - 1}"} for row in range(1, 9)]
    assert one.edit(*back).status_code == 200
    left = [p for p in one.pieces() if p["block_id"]]
    assert [(p["id"], p["text"]) for p in left] == [(p["id"], p["text"]) for p in before]


def test_a_piece_that_does_not_change_is_not_embedded_again(admin):
    one = admin([of(LONG)])
    before = one.pieces()
    assert one.edit({"row": 8, "column": 0, "text": "Hall"}).status_code == 200
    after = one.pieces()
    assert after[0] == before[0]
    assert one.embedder.asked == [[after[1]["text"]]]


def test_a_new_column_of_a_grid_never_takes_the_labels_of_another(admin):
    one = admin([of(GRID)])
    block = one.block()
    assert block["table"]["grid"] is True
    assert block["to_check"] == 0
    [fifth] = one.pieces()
    assert (fifth["scheme"], fifth["semester"]) == ("2022", "5")
    r = one.edit({"row": 2, "column": 1, "text": "BXX301"})
    assert r.status_code == 200
    pieces = {p["semester"]: p for p in r.json()["pieces"]}
    assert set(pieces) == {"3", "5"}
    assert pieces["5"] == fifth
    assert "12-01-2027: BXX301" in pieces["3"]["text"]
    assert (pieces["3"]["scheme"], pieces["3"]["branch"], pieces["3"]["category"]) == (
        "2022",
        "all",
        "Timetable and hall ticket",
    )
    one.label(fifth["id"], semester="3", category="Timetable and hall ticket")
    r = one.edit(
        {"row": 3, "column": 1, "text": "BXX302"}, {"row": 3, "column": 2, "text": "BXX509"}
    )
    after = {p["id"]: p for p in r.json()["pieces"]}
    assert set(after) == {fifth["id"], pieces["3"]["id"]}
    assert "BXX509" in after[fifth["id"]]["text"]
    assert after[fifth["id"]]["semester"] == "3"
    assert "BXX302" in after[pieces["3"]["id"]]["text"]


def test_a_blank_date_of_a_grid_is_to_check(admin):
    rows = GRID.filled()
    rows[3][0] = ""
    one = admin([of(table(rows, header_rows=2))])
    block = one.block()
    assert block["to_check"] == 1
    assert cell(block, 3, 0)["check"] == "empty"
    assert cell(block, 3, 1)["check"] is None
    assert "Date: not given; Time: 2.00 pm; Exam: BXX502" in one.pieces()[0]["text"]
    assert one.edit({"row": 3, "column": 0, "text": "13-01-2027"}).status_code == 200
    assert "13-01-2027: BXX502" in one.pieces()[0]["text"]


def test_the_first_date_of_a_grid_never_turns_codes_into_the_exam_time(admin):
    one = admin([of(GRID)])
    for text, line in (
        ("", "Date: not given; Time: 2.00 pm; Exam: BXX501"),
        ("12 Jan 2027", "12 Jan 2027: BXX501"),
    ):
        r = one.edit({"row": 2, "column": 0, "text": text})
        assert r.json()["block"]["table"]["grid"] is True
        [piece] = r.json()["pieces"]
        assert "Exam time: 2.00 pm." in piece["text"]
        assert line in piece["text"]


def test_a_checked_cell_leaves_pieces_alone_that_older_rules_made(admin, pool):
    one = admin([of(LIST)])
    piece = one.pieces()[0]["id"]
    with pool.connection() as c:
        c.execute("update chunks set text = 'Made by older rules.' where id = %s", (piece,))
        c.commit()
    assert one.edit({"row": 3, "column": 0, "checked": True}).status_code == 200
    assert [(p["id"], p["text"]) for p in one.pieces()] == [(piece, "Made by older rules.")]


@pytest.mark.usefixtures("category_samples")
def test_a_list_that_becomes_a_grid_gets_the_labels_of_its_columns(admin):
    rows = GRID.filled()
    rows[2][0] = rows[3][0] = "soon"
    one = admin([of(table(rows, header_rows=2))])
    assert one.block()["table"]["grid"] is False
    before = {piece["id"] for piece in one.pieces()}
    r = one.edit(
        {"row": 2, "column": 0, "text": "12-01-2027"},
        {"row": 3, "column": 0, "text": "13-01-2027"},
    )
    assert r.json()["block"]["table"]["grid"] is True
    [piece] = r.json()["pieces"]
    assert piece["id"] not in before
    assert (piece["scheme"], piece["semester"], piece["branch"]) == ("2022", "5", "all")
    back = one.edit({"row": 2, "column": 0, "text": "a"}, {"row": 3, "column": 0, "text": "b"})
    assert back.json()["block"]["table"]["grid"] is False
    [piece] = back.json()["pieces"]
    assert (piece["scheme"], piece["semester"], piece["branch"]) == (None, None, None)
    assert piece["category"]


def test_a_table_without_any_value_gets_its_first_piece(admin):
    one = admin([of(table([["Date", "Code"], ["", ""]]))])
    assert one.pieces() == []
    assert one.block()["to_check"] == 2
    r = one.edit({"row": 1, "column": 1, "text": "BXX501"})
    assert r.status_code == 200
    [piece] = r.json()["pieces"]
    assert piece["text"] == "Notice\n\nDate: not given; Code: BXX501."
    assert (piece["scheme"], piece["semester"], piece["branch"]) == (None, None, None)
    assert (piece["status"], piece["page_no"]) == ("pending", 1)
    r = one.edit({"row": 1, "column": 1, "text": ""})
    assert (r.status_code, r.json()["pieces"]) == (200, [])


def test_the_text_of_a_table_is_changed_only_in_the_table(admin):
    one = admin([Block("text", "All dates are final."), of(LIST)])
    text, piece = one.pieces()
    r = one.client.patch(f"/api/admin/chunks/{piece['id']}", json={"text": "Free text."})
    assert (r.status_code, r.json()) == (409, {"detail": "edit the table instead"})
    r = one.client.patch(f"/api/admin/chunks/{piece['id']}", json={"branch": "CS"})
    assert (r.status_code, r.json()["block_id"]) == (200, one.block()["id"])
    r = one.client.patch(f"/api/admin/chunks/{text['id']}", json={"text": "Free text."})
    assert (r.status_code, r.json()["block_id"]) == (200, None)


def test_a_merged_table_keeps_the_older_text(admin):
    old = admin([Block("text", "Older rule about dates.")])
    assert old.approve().status_code == 200
    target = old.pieces()[0]["id"]
    one = admin([of(LIST)])
    assert one.approve("update", target).status_code == 200
    [piece] = one.pieces()
    assert "Older rule about dates." in piece["text"]
    assert piece["block_id"] is None
    assert one.block()["to_check"] == 0
    r = one.edit({"row": 3, "column": 0, "text": "14-01-2027"})
    assert r.json() == {"detail": "document is not pending"}
    for step in ("withdraw", "restore"):
        assert one.client.post(f"/api/admin/documents/{one.id}/{step}").status_code == 200
    r = one.edit({"row": 3, "column": 0, "text": "14-01-2027"})
    assert (r.status_code, r.json()) == (
        409,
        {"detail": "this table was merged into other text; edit the text"},
    )
    assert one.edit({"row": 9, "column": 9, "checked": True}).status_code == 409
    r = one.client.patch(f"/api/admin/chunks/{piece['id']}", json={"text": "New text."})
    assert r.status_code == 200


def test_a_table_that_a_newer_document_replaced_in_part_is_not_edited(admin):
    one = admin([of(LONG)])
    assert one.approve().status_code == 200
    first, second = one.pieces()
    newer = admin([of(LIST)])
    assert newer.approve("replace", first["id"]).status_code == 200
    assert newer.pieces()[0]["block_id"] == newer.block()["id"]
    for step in ("withdraw", "restore"):
        assert one.client.post(f"/api/admin/documents/{one.id}/{step}").status_code == 200
    before = one.document()
    assert [piece["status"] for piece in before["pieces"]] == ["replaced", "pending"]
    r = one.edit({"row": 1, "column": 1, "text": "short"})
    assert (r.status_code, r.json()) == (
        409,
        {"detail": "a newer document replaced part of this table; upload the table again"},
    )
    assert one.document() == before


def test_one_merged_piece_frees_every_piece_of_its_table(admin):
    old = admin([Block("text", "Older rule about rooms.")])
    assert old.approve().status_code == 200
    target = old.pieces()[0]["id"]
    one = admin([of(LONG), of(LIST)])
    first, second, third = (piece["id"] for piece in one.pieces())
    for piece in (first, second, third):
        one.label(piece, scheme="2022", semester="5")
    actions = [
        {"chunk_id": first, "action": "update", "target_id": target},
        {"chunk_id": second, "action": "add"},
        {"chunk_id": third, "action": "add"},
    ]
    r = one.client.post(f"/api/admin/documents/{one.id}/approve", json={"actions": actions})
    assert r.status_code == 200
    owners = {piece["id"]: piece["block_id"] for piece in one.pieces()}
    assert owners == {first: None, second: None, third: one.block(1)["id"]}


def test_cells_to_check_never_stop_an_approval(admin):
    one = admin([of(LIST)])
    assert one.block()["to_check"] == 2
    assert one.approve().status_code == 200
    assert one.document()["status"] == "approved"


def test_an_edit_is_logged_with_the_old_and_the_new_text(admin, pool):
    one = admin([of(LIST)])
    block = one.block()["id"]
    edits = [
        {"row": 3, "column": 0, "text": " 14-01-2027 "},
        {"row": 2, "column": 2, "checked": True},
        {"row": 1, "column": 0, "split": True},
    ]
    assert one.edit(*edits).status_code == 200
    logged = [
        {"row": 3, "column": 0, "action": "text", "old": "", "new": "14-01-2027"},
        {"row": 2, "column": 2, "action": "checked", "old": "600", "new": "600"},
        {"row": 1, "column": 0, "action": "split", "old": "12-01-2027", "new": "12-01-2027"},
    ]
    assert log(pool, "table.edit", block) == [
        ("success", "admin", "block", block, {"edits": logged})
    ]


def test_an_edit_waits_while_the_document_is_being_approved(admin, pool):
    one = admin([of(LIST)])
    block = one.block()["id"]
    change = {"row": 3, "column": 0, "text": "14-01-2027"}
    with ThreadPoolExecutor(1) as threads:
        with pool.connection() as approving:
            approving.execute("select 1 from documents where id = %s for update", (one.id,))
            waiting = threads.submit(one.edit, change, block=block)
            with pytest.raises(TimeoutError):
                waiting.result(timeout=0.3)
            approving.execute("update documents set status = 'approved' where id = %s", (one.id,))
            approving.commit()
        assert waiting.result(timeout=5).status_code == 409
    assert cell(one.block(), 3, 0)["text"] == ""
