from datetime import datetime, timedelta, timezone

import numpy as np
from test_documents import pdf_bytes

from app.adapters.fakes import FakeEmbedder

IST = timezone(timedelta(hours=5, minutes=30))
TEXT = ["Phones and smart watches are not allowed in the examination hall."]


def upload(client, lines=TEXT, title="Exam day rules"):
    r = client.post(
        "/api/admin/documents",
        data={"title": title, "issued_on": "2026-12-01", "scheme": "2022", "semester": "5"},
        files={"file": ("rules.pdf", pdf_bytes(lines), "application/pdf")},
    )
    assert r.status_code == 201
    doc_id = r.json()["id"]
    pieces = client.get(f"/api/admin/documents/{doc_id}").json()["pieces"]
    return doc_id, pieces


def label(client, piece_id, **values):
    body = {"branch": "all", "category": "Exam day", **values}
    return client.patch(f"/api/admin/chunks/{piece_id}", json=body)


def test_edit_labels_and_text(client, pool):
    _, pieces = upload(client)
    piece_id = pieces[0]["id"]
    r = label(
        client, piece_id, branch="CS", text="Phones are not allowed.", valid_until="2027-01-31"
    )
    assert r.status_code == 200
    body = r.json()
    assert (body["branch"], body["category"], body["text"]) == (
        "CS",
        "Exam day",
        "Phones are not allowed.",
    )
    with pool.connection() as c:
        until, model, vector = c.execute(
            "select valid_until, embedding_model, embedding from chunks where id = %s",
            (piece_id,),
        ).fetchone()
    expected = FakeEmbedder().embed_passages(["Phones are not allowed."])[0]
    assert np.allclose(vector.to_numpy(), expected)
    assert until == datetime(2027, 1, 31, 23, 59, 59, tzinfo=IST)
    assert model == "fake-embedder"


def test_edit_refuses_bad_values(client):
    _, pieces = upload(client)
    piece_id = pieces[0]["id"]
    r = label(client, piece_id, branch="XX")
    assert (r.status_code, r.json()) == (422, {"detail": "unknown branch"})
    r = label(client, piece_id, category="Sports")
    assert (r.status_code, r.json()) == (422, {"detail": "unknown category"})
    assert label(client, piece_id, scheme="2019").status_code == 422
    assert label(client, piece_id, semester="9").status_code == 422
    assert label(client, piece_id, text="").status_code == 422
    assert client.patch(f"/api/admin/chunks/{piece_id}", json={"colour": "red"}).status_code == 422
    r = client.patch("/api/admin/chunks/999999", json={"branch": "CS"})
    assert (r.status_code, r.json()) == (404, {"detail": "piece not found"})


def test_approve_then_edit_is_refused_and_matches_show_on_the_next_upload(client):
    doc_id, pieces = upload(client)
    for piece in pieces:
        assert label(client, piece["id"]).status_code == 200
    actions = [{"chunk_id": p["id"], "action": "add", "target_id": None} for p in pieces]
    r = client.post(f"/api/admin/documents/{doc_id}/approve", json={"actions": actions})
    assert (r.status_code, r.json()) == (200, {"invalidated": [], "blocked": []})
    r = label(client, pieces[0]["id"], branch="EC")
    assert (r.status_code, r.json()) == (409, {"detail": "only pending pieces can be edited"})

    _, again = upload(client, title="Revised exam day rules")
    match = again[0]["matches"][0]
    assert match["id"] == pieces[0]["id"]
    assert match["document_title"] == "Exam day rules"
    assert match["similarity"] == 0.966
    assert set(match) == {
        "id",
        "document_title",
        "text",
        "scheme",
        "semester",
        "branch",
        "similarity",
    }


def test_unrelated_pieces_are_not_matches(client):
    doc_id, pieces = upload(client, lines=["Revaluation fee is Rs 400 per paper."])
    for piece in pieces:
        assert label(client, piece["id"], category="Revaluation").status_code == 200
    actions = [{"chunk_id": p["id"], "action": "add", "target_id": None} for p in pieces]
    r = client.post(f"/api/admin/documents/{doc_id}/approve", json={"actions": actions})
    assert r.status_code == 200
    _, other = upload(client, lines=["The canteen opens at noon on weekdays only."])
    assert all(m["id"] not in {p["id"] for p in pieces} for m in other[0]["matches"])


def test_approve_errors_come_back_as_details(client):
    doc_id, pieces = upload(client)
    r = client.post(f"/api/admin/documents/{doc_id}/approve", json={"actions": []})
    assert (r.status_code, r.json()) == (422, {"detail": "every pending piece needs one action"})
    r = client.post("/api/admin/documents/999999/approve", json={"actions": []})
    assert (r.status_code, r.json()) == (404, {"detail": "document not found"})


def test_withdraw_through_the_api(client):
    doc_id, pieces = upload(client)
    for piece in pieces:
        label(client, piece["id"])
    actions = [{"chunk_id": p["id"], "action": "add", "target_id": None} for p in pieces]
    client.post(f"/api/admin/documents/{doc_id}/approve", json={"actions": actions})
    r = client.post(f"/api/admin/documents/{doc_id}/withdraw")
    assert (r.status_code, r.json()) == (200, {"invalidated": [], "blocked": []})
    r = client.post(f"/api/admin/documents/{doc_id}/withdraw")
    assert (r.status_code, r.json()) == (409, {"detail": "document is not approved"})
    assert client.get(f"/api/admin/documents/{doc_id}").json()["status"] == "withdrawn"


def test_matches_are_the_closest_three_for_each_piece(client):
    words = "phones and smart watches are banned in the examination hall during every paper"
    ids = []
    for extra in ("", " one", " one two", " one two three"):
        doc_id, pieces = upload(client, lines=[words + extra], title="Ban")
        label(client, pieces[0]["id"])
        body = {"actions": [{"chunk_id": pieces[0]["id"], "action": "add", "target_id": None}]}
        assert client.post(f"/api/admin/documents/{doc_id}/approve", json=body).status_code == 200
        ids.append(pieces[0]["id"])
    doc_id, _ = upload(client, lines=[words], title="Ban")
    (piece,) = client.get(f"/api/admin/documents/{doc_id}").json()["pieces"]
    found = piece["matches"]
    assert [m["id"] for m in found] == ids[:3]
    assert [m["similarity"] for m in found] == sorted(
        (m["similarity"] for m in found), reverse=True
    )
    assert found[0]["similarity"] == 1.0

    edited = label(client, piece["id"], text="The canteen opens at noon on weekdays only.").json()
    assert all(m["id"] not in ids for m in edited["matches"])


def test_each_piece_gets_its_own_three_matches(client):
    first = "phones and smart watches are banned in the examination hall during every paper"
    second = "revaluation forms with the fee receipt reach the exam section before friday noon"
    for words in (first, second):
        for extra in ("", " one", " one two", " one two three"):
            doc_id, pieces = upload(client, lines=[words + extra], title="Zzban")
            label(client, pieces[0]["id"])
            body = {"actions": [{"chunk_id": pieces[0]["id"], "action": "add", "target_id": None}]}
            r = client.post(f"/api/admin/documents/{doc_id}/approve", json=body)
            assert r.status_code == 200
    r = client.post(
        "/api/admin/documents",
        data={"title": "Zzban", "issued_on": "2026-12-01", "scheme": "2022", "semester": "5"},
        files={"file": ("rules.pdf", pdf_bytes([first], [second]), "application/pdf")},
    )
    pieces = client.get(f"/api/admin/documents/{r.json()['id']}").json()["pieces"]
    assert [len(p["matches"]) for p in pieces] == [3, 3]
    assert pieces[0]["matches"][0]["text"].endswith(first)
    assert pieces[1]["matches"][0]["text"].endswith(second)
