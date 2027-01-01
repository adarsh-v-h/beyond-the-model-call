from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from test_documents import pdf_bytes

from app.adapters.fakes import InMemoryFileStore
from app.config import load_config
from app.main import create_app
from app.parts import build_parts

PDF = pdf_bytes(["Phones are not allowed in the examination hall.", "Carry your ID card."])
FORM = {"title": "Exam day rules", "issued_on": "2026-12-01", "scheme": "all", "semester": "all"}


def upload(client, data=PDF, name="rules.pdf", **form):
    return client.post(
        "/api/admin/documents",
        data={**FORM, **form},
        files={"file": (name, data, "application/pdf")},
    )


def test_upload_then_read_it_back(client):
    r = upload(client)
    assert r.status_code == 201
    created = r.json()
    assert set(created) == {"id", "pieces"}
    assert created["pieces"] >= 1
    doc_id = created["id"]

    listed = client.get("/api/admin/documents").json()
    assert listed[0]["id"] == doc_id
    assert set(listed[0]) == {
        "id",
        "title",
        "issued_on",
        "uploaded_at",
        "status",
        "pieces",
        "to_check",
    }
    assert listed[0]["status"] == "pending"
    assert listed[0]["pieces"] == created["pieces"]

    detail = client.get(f"/api/admin/documents/{doc_id}").json()
    assert detail["title"] == "Exam day rules"
    assert detail["issued_on"] == "2026-12-01"
    assert detail["pages"] == 1
    piece = detail["pieces"][0]
    assert set(piece) == {
        "id",
        "page_no",
        "text",
        "scheme",
        "semester",
        "branch",
        "category",
        "status",
        "matches",
        "block_id",
    }
    assert "Phones are not allowed" in piece["text"]
    assert (piece["scheme"], piece["semester"], piece["status"]) == ("all", "all", "pending")

    page = client.get(f"/api/admin/documents/{doc_id}/pages/1")
    assert page.status_code == 200
    assert page.headers["content-type"] == "image/png"
    assert page.content[:4] == b"\x89PNG"


def test_newest_document_comes_first(client):
    first = upload(client, title="First").json()["id"]
    second = upload(client, title="Second").json()["id"]
    ids = [d["id"] for d in client.get("/api/admin/documents").json()]
    assert ids.index(second) < ids.index(first)


def test_missing_document_and_page(client):
    r = client.get("/api/admin/documents/999999")
    assert r.status_code == 404
    assert r.json() == {"detail": "document not found"}
    doc_id = upload(client).json()["id"]
    r = client.get(f"/api/admin/documents/{doc_id}/pages/9")
    assert r.status_code == 404
    assert r.json() == {"detail": "page not found"}


def test_semester_number_is_accepted(client):
    assert upload(client, scheme="2022", semester="5").status_code == 201


def test_bad_form_values_are_refused(client):
    assert upload(client, scheme="2019").status_code == 422
    assert upload(client, semester="9").status_code == 422
    assert upload(client, semester="five").status_code == 422
    assert upload(client, title="").status_code == 422
    assert upload(client, title="x" * 201).status_code == 422
    assert upload(client, issued_on="1 Dec").status_code == 422


def test_a_file_that_is_not_a_pdf_or_image_is_refused(client):
    r = upload(client, data=b"hello", name="notes.txt")
    assert r.status_code == 415
    assert r.json() == {"detail": "unsupported file"}


def test_a_fault_of_ours_is_not_reported_as_an_unsupported_file(settings, pool):
    class BrokenStore(InMemoryFileStore):
        def save(self, key, data):
            raise ValueError("bad file key")

    parts = replace(build_parts(settings, fake=True), file_store=BrokenStore())
    app = create_app(parts=parts, pool=pool, config=load_config())
    with TestClient(app) as c, pytest.raises(ValueError, match="bad file key"):
        upload(c)


def test_a_file_over_the_limit_is_refused_with_the_limit_in_the_message(client):
    r = upload(client, data=b"%PDF" + b"0" * (20 * 1024 * 1024))
    assert r.status_code == 422
    assert r.json()["detail"][0]["msg"] == "file is larger than 20 MB"
    assert r.json()["detail"][0]["loc"] == ["body", "file"]
