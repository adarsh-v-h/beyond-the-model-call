import pytest
from test_approval import (
    CS5,
    EMB,
    SEM5,
    blocks,
    is_valid,
    make_answer,
    make_chunk,
    make_doc,
    overrides,
    status_of,
    statuses,
)
from test_ask import seed
from test_ask_api import ask, events, make_client

from app.config import load_config
from app.documents.approve import Action, approve, restore, withdraw
from app.documents.errors import DocumentError, Problem
from tests.replies import found


@pytest.fixture
def config():
    return load_config()


def refused(conn, document):
    with pytest.raises(DocumentError) as error:
        restore(conn, document)
    return error.value.problem, error.value.detail


def rows_of(rows, first):
    return {row for row in rows if row[0] == first}


def test_restore_puts_the_document_and_its_pieces_back_in_review(conn, config):
    doc = make_doc(conn)
    used = make_chunk(conn, doc, "Carry the hall ticket every day.", SEM5)
    skipped = make_chunk(conn, doc, "Page footer text.", SEM5)
    other = make_doc(conn, "withdrawn")
    other_piece = make_chunk(conn, other, "Another notice.", SEM5, "withdrawn")
    approve(conn, EMB, config, doc, [Action(used, "add"), Action(skipped, "skip")])
    answer = make_answer(conn, SEM5, "hall ticket rule", sources=[used])
    withdraw(conn, doc)
    assert restore(conn, doc) == 2
    assert status_of(conn, "documents", doc) == "pending"
    assert statuses(conn, [used, skipped]) == ["pending", "pending"]
    assert status_of(conn, "documents", other) == "withdrawn"
    assert status_of(conn, "chunks", other_piece) == "withdrawn"
    assert is_valid(conn, answer) is False


def test_restore_leaves_a_replaced_piece_retired(conn, config):
    doc = make_doc(conn)
    old = make_chunk(conn, doc, "Submit by 5 January.", SEM5)
    kept = make_chunk(conn, doc, "Carry the hall ticket every day.", SEM5)
    approve(conn, EMB, config, doc, [Action(old, "add"), Action(kept, "add")])
    newer = make_doc(conn)
    new = make_chunk(conn, newer, "Submit by 10 January.", SEM5)
    approve(conn, EMB, config, newer, [Action(new, "replace", old)])
    withdraw(conn, doc)
    assert restore(conn, doc) == 1
    assert statuses(conn, [old, kept, new]) == ["replaced", "pending", "approved"]


def test_restore_lifts_only_the_blocks_of_the_pieces_that_came_back(conn, config):
    wide = make_chunk(conn, make_doc(conn, "approved"), "Submit by 5 January.", SEM5, "approved")
    answer = make_answer(conn, SEM5, "project deadline", sources=[wide])
    doc, other = make_doc(conn), make_doc(conn)
    mine = make_chunk(conn, doc, "CS submit by 10 January.", CS5)
    theirs = make_chunk(conn, other, "CS labs submit by 12 January.", CS5)
    approve(conn, EMB, config, doc, [Action(mine, "replace", wide)])
    approve(conn, EMB, config, other, [Action(theirs, "replace", wide)])
    withdraw(conn, doc)
    restore(conn, doc)
    assert rows_of(blocks(conn), answer) == {(answer, theirs)}
    assert rows_of(overrides(conn), wide) == {(wide, theirs)}
    again = approve(conn, EMB, config, doc, [Action(mine, "replace", wide)])
    assert answer in again.blocked
    assert (answer, mine) in blocks(conn)
    assert rows_of(overrides(conn), wide) == {(wide, theirs), (wide, mine)}


@pytest.mark.parametrize("status", ["pending", "approved"])
def test_restore_only_a_withdrawn_document(conn, status):
    doc = make_doc(conn, status)
    piece = make_chunk(conn, doc, "Carry the hall ticket every day.", SEM5, status)
    assert refused(conn, doc) == (Problem.CONFLICT, "document is not withdrawn")
    assert status_of(conn, "documents", doc) == status
    assert status_of(conn, "chunks", piece) == status


def test_restore_an_unknown_document(conn):
    assert refused(conn, 999999) == (Problem.NOT_FOUND, "document not found")


def test_a_document_with_only_replaced_pieces_has_nothing_to_restore(conn):
    doc = make_doc(conn, "withdrawn")
    piece = make_chunk(conn, doc, "Submit by 5 January.", SEM5, "replaced")
    assert refused(conn, doc) == (Problem.CONFLICT, "document has no pieces to restore")
    assert status_of(conn, "documents", doc) == "withdrawn"
    assert status_of(conn, "chunks", piece) == "replaced"


def test_a_restored_document_answers_only_after_a_new_approval(settings, pool):
    doc, piece = seed(pool, "frabjous reprint counter room nine", SEM5, title="Frabjous notice")
    reply = found("Room nine.", 1)
    with make_client(settings, pool, [reply, reply]) as client:
        question = "frabjous reprint counter room"
        assert events(ask(client, question))[-1][0] == "done"
        assert client.post(f"/api/admin/documents/{doc}/withdraw").status_code == 200
        r = client.post(f"/api/admin/documents/{doc}/restore")
        assert (r.status_code, r.json()) == (200, {"pieces": 1})
        assert events(ask(client, question))[-1][0] == "fallback"
        detail = client.get(f"/api/admin/documents/{doc}").json()
        assert (detail["status"], detail["pieces"][0]["status"]) == ("pending", "pending")
        r = client.post(f"/api/admin/documents/{doc}/restore")
        assert (r.status_code, r.json()) == (409, {"detail": "document is not withdrawn"})
        body = {"actions": [{"chunk_id": piece, "action": "add"}]}
        assert client.post(f"/api/admin/documents/{doc}/approve", json=body).status_code == 200
        name, done = events(ask(client, question))[-1]
        assert (name, done["answer"], done["path"]) == ("done", "Room nine.", "new")
        r = client.post("/api/admin/documents/999999/restore")
        assert (r.status_code, r.json()) == (404, {"detail": "document not found"})


def test_done_removes_an_unanswered_question_until_it_is_asked_again(settings, pool):
    with make_client(settings, pool, []) as client:

        def rows():
            listed = client.get("/api/admin/unanswered").json()
            return {row["question_text"]: row for row in listed}

        asked = ("manxome exam foe", "calloway exam frumious", "jabberwock exam shuns")
        for question in (*asked, "calloway exam frumious"):
            ask(client, question)
        before = rows()
        assert set(asked) <= set(before)
        assert before["calloway exam frumious"]["asked_count"] == 2
        path = f"/api/admin/unanswered/{before['calloway exam frumious']['id']}"
        r = client.delete(path)
        assert (r.status_code, r.content) == (204, b"")
        after = rows()
        assert set(before) - set(after) == {"calloway exam frumious"}
        r = client.delete(path)
        assert (r.status_code, r.json()) == (404, {"detail": "question not found"})
        ask(client, "calloway exam frumious")
        assert rows()["calloway exam frumious"]["asked_count"] == 1
