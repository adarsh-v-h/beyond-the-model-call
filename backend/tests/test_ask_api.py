import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from test_ask import CS5, EMB, SEM5, seed

from app.adapters.fakes import FakeAnswerModel
from app.config import load_config
from app.main import create_app
from app.parts import build_parts
from tests.replies import found


def make_client(settings, pool, replies):
    parts = replace(build_parts(settings, fake=True), answer_model=FakeAnswerModel(replies))
    config = load_config().model_copy(update={"retrieve_min": 0.55, "similar_question_min": 0.75})
    return TestClient(create_app(parts=parts, pool=pool, config=config))


def events(response):
    found = []
    for block in response.text.replace("\r\n", "\n").split("\n\n"):
        name, data = None, None
        for line in block.split("\n"):
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:"):
                data = json.loads(line[5:].strip())
        if name:
            found.append((name, data))
    return found


def ask(client, question, branch="CS", semester=5, scheme="2022"):
    return client.post(
        "/api/ask",
        json={"question": question, "scheme": scheme, "semester": semester, "branch": branch},
    )


def test_ask_streams_tokens_then_done(settings, pool):
    seed(pool, "vorpal hall ticket download steps", SEM5, title="Vorpal notice")
    with make_client(settings, pool, [found("Download it from the portal.", 1)]) as client:
        r = ask(client, "vorpal hall ticket download")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        got = events(r)
        assert got[0][0] == "token"
        name, done = got[-1]
        assert name == "done"
        assert done["answer"] == "Download it from the portal."
        assert done["sources"][0]["title"] == "Vorpal notice"
        assert done["path"] == "new"


def test_ask_refuses_a_bad_profile(settings, pool):
    with make_client(settings, pool, []) as client:
        assert ask(client, "When is the exam?", semester=9).status_code == 422
        assert ask(client, "When is the exam?", scheme="2019").status_code == 422
        assert ask(client, "", branch="CS").status_code == 422
        r = ask(client, "When is the exam?", branch="XX")
        assert (r.status_code, r.json()) == (422, {"detail": "unknown branch"})


def test_three_reports_hide_an_answer_until_an_admin_looks(settings, pool):
    seed(pool, "tumtum grace marks rules", SEM5)
    with make_client(settings, pool, [found("Up to 5 marks.", 1)]) as client:
        answer_id = events(ask(client, "tumtum grace marks rules"))[-1][1]["answer_id"]
        assert events(ask(client, "tumtum grace marks rules"))[-1][1]["path"] == "exact"
        report = f"/api/answers/{answer_id}/report"
        assert client.post(report, json={"session_id": "session-a1"}).json() == {"reports": 1}
        assert client.post(report, json={"session_id": "session-a1"}).json() == {"reports": 1}
        assert client.post(report, json={"session_id": "session-b2"}).json() == {"reports": 2}
        assert client.post(report, json={"session_id": "session-c3"}).json() == {"reports": 3}
        name, data = events(ask(client, "tumtum grace marks rules"))[-1]
        assert (name, data["kind"], data["path"]) == ("fallback", "not_found", "fallback")

        listed = client.get("/api/admin/answers", params={"reported": "true"}).json()
        row = next(a for a in listed if a["id"] == answer_id)
        assert (row["reports"], row["is_valid"]) == (3, False)
        assert row["question_text"] == "tumtum grace marks rules"
        assert set(row) == {
            "id",
            "question_text",
            "answer_text",
            "scheme",
            "semester",
            "branch",
            "reports",
            "is_valid",
            "is_manual",
        }

        r = client.patch(f"/api/admin/answers/{answer_id}", json={"is_valid": True})
        assert (r.json()["reports"], r.json()["is_valid"]) == (0, True)
        done = events(ask(client, "tumtum grace marks rules"))[-1][1]
        assert (done["path"], done["answer"]) == ("exact", "Up to 5 marks.")

        r = client.post("/api/answers/999999/report", json={"session_id": "session-a1"})
        assert (r.status_code, r.json()) == (404, {"detail": "answer not found"})
        assert client.post(report, json={"session_id": "short"}).status_code == 422


@pytest.mark.parametrize(
    ("question", "edit", "ec_answer"),
    [
        ("frumious project submission", {"is_valid": True}, "Submit on 30 May."),
        ("vorpal dissertation deadline", {"answer_text": "By 30 May."}, "By 30 May."),
    ],
    ids=["mark_correct", "edit"],
)
def test_a_hidden_answer_comes_back_with_its_branch_block(
    settings, pool, question, edit, ec_answer
):
    seed(pool, question, SEM5)
    replies = [found("Submit on 30 May.", 1), found("CS: submit on 6 June.", 1)]
    with make_client(settings, pool, replies) as client:
        model = client.app.state.parts.answer_model
        shared = events(ask(client, question, branch="EC"))[-1][1]["answer_id"]
        for session in ("session-a1", "session-b2", "session-c3"):
            client.post(f"/api/answers/{shared}/report", json={"session_id": session})
        doc, piece = seed(pool, question, CS5, "CS project date", "pending")
        r = client.post(
            f"/api/admin/documents/{doc}/approve",
            json={"actions": [{"chunk_id": piece, "action": "add", "target_id": None}]},
        )
        assert r.status_code == 200
        r = client.patch(f"/api/admin/answers/{shared}", json=edit)
        assert r.json()["is_valid"] is True
        calls = len(model.calls)

        cs = events(ask(client, question))[-1][1]
        assert (cs["path"], cs["answer"]) == ("new", "CS: submit on 6 June.")
        assert cs["answer_id"] != shared
        assert len(model.calls) == calls + 1

        ec = events(ask(client, question, branch="EC"))[-1][1]
        assert (ec["path"], ec["answer"], ec["answer_id"]) == ("exact", ec_answer, shared)
        assert len(model.calls) == calls + 1


def test_an_admin_edit_is_kept_and_served(settings, pool):
    seed(pool, "slithy scribe request steps", SEM5)
    with make_client(settings, pool, [found("Ask the office.", 1)]) as client:
        answer_id = events(ask(client, "slithy scribe request steps"))[-1][1]["answer_id"]
        assert events(ask(client, "slithy scribe request steps"))[-1][1]["path"] == "exact"
        r = client.patch(
            f"/api/admin/answers/{answer_id}", json={"answer_text": "Apply to the principal."}
        )
        assert r.status_code == 200
        assert (r.json()["answer_text"], r.json()["is_manual"]) == ("Apply to the principal.", True)
        done = events(ask(client, "slithy scribe request steps"))[-1][1]
        assert (done["path"], done["answer"]) == ("exact", "Apply to the principal.")
        r = client.patch("/api/admin/answers/999999", json={"is_valid": False})
        assert (r.status_code, r.json()) == (404, {"detail": "answer not found"})


def test_unanswered_questions_are_listed_most_asked_first(settings, pool):
    seed(pool, "mome raths cafeteria", SEM5)
    with make_client(settings, pool, []) as client:
        for _ in range(3):
            ask(client, "brillig exam gyre gimble")
        ask(client, "outgrabe exam borogoves")
        listed = client.get("/api/admin/unanswered").json()
        texts = [u["question_text"] for u in listed]
        assert texts.index("brillig exam gyre gimble") < texts.index("outgrabe exam borogoves")
        first = next(u for u in listed if u["question_text"] == "brillig exam gyre gimble")
        assert first["asked_count"] == 3
        assert set(first) == {
            "id",
            "question_text",
            "scheme",
            "semester",
            "branch",
            "asked_count",
            "category",
        }


def test_approving_through_the_api_clears_memory(settings, pool):
    seed(pool, "uffish oral exam venue hall", SEM5)
    replies = [found("Hall A.", 1), found("CS: Hall B.", 1, 2)]
    with make_client(settings, pool, replies) as client:
        shared = events(ask(client, "uffish oral exam venue"))[-1][1]["answer_id"]
        assert events(ask(client, "uffish oral exam venue"))[-1][1]["path"] == "exact"
        doc, piece = seed(pool, "uffish oral exam venue hall b", CS5, "CS venue", "pending")
        r = client.post(
            f"/api/admin/documents/{doc}/approve",
            json={"actions": [{"chunk_id": piece, "action": "add", "target_id": None}]},
        )
        assert shared in r.json()["blocked"]
        done = events(ask(client, "uffish oral exam venue"))[-1][1]
        assert done["path"] == "new"
        assert done["answer_id"] != shared
    assert EMB.model_name == "fake-embedder"


def test_a_withdrawn_branch_notice_gives_the_shared_answer_back(settings, pool):
    seed(pool, "manxome viva slot list", SEM5)
    replies = [found("Slot list A.", 1), found("CS slot list B.", 2)]
    with make_client(settings, pool, replies) as client:
        shared = events(ask(client, "manxome viva slot list"))[-1][1]["answer_id"]
        doc, piece = seed(pool, "manxome viva slot list", CS5, "CS slots", "pending")
        approve = {"actions": [{"chunk_id": piece, "action": "add", "target_id": None}]}
        client.post(f"/api/admin/documents/{doc}/approve", json=approve)
        assert events(ask(client, "manxome viva slot list"))[-1][1]["answer_id"] != shared
        r = client.post(f"/api/admin/documents/{doc}/withdraw")
        assert shared in r.json()["blocked"]
        done = events(ask(client, "manxome viva slot list"))[-1][1]
        assert (done["path"], done["answer_id"]) == ("exact", shared)


def test_an_edit_cannot_write_and_hide_at_once(settings, pool):
    seed(pool, "tulgey wood lab hours", SEM5)
    with make_client(settings, pool, [found("Nine to five.", 1)]) as client:
        answer_id = events(ask(client, "tulgey wood lab hours"))[-1][1]["answer_id"]
        body = {"answer_text": "Ten to four.", "is_valid": False}
        assert client.patch(f"/api/admin/answers/{answer_id}", json=body).status_code == 422
        listed = client.get("/api/admin/answers").json()
        row = next(a for a in listed if a["id"] == answer_id)
        assert (row["answer_text"], row["is_valid"]) == ("Nine to five.", True)
        assert row["is_manual"] is False
        done = events(ask(client, "tulgey wood lab hours"))[-1][1]
        assert (done["path"], done["answer"]) == ("exact", "Nine to five.")


def test_a_long_question_gets_the_message_and_a_huge_one_is_refused(settings, pool):
    with make_client(settings, pool, []) as client:
        (event,) = events(ask(client, "When is the exam " + "x" * 500))
        assert (event[0], event[1]["kind"]) == ("fallback", "too_long")
        assert ask(client, "x" * 2001).status_code == 422


def test_a_bad_profile_value_is_refused_the_same_way_everywhere(settings, pool):
    with make_client(settings, pool, []) as client:
        _, piece = seed(pool, "bandersnatch note", CS5, status="pending")
        form = {"title": "T", "issued_on": "2026-12-01", "scheme": "all", "semester": "all"}
        file = {"file": ("a.pdf", b"%PDF", "application/pdf")}
        for field, bad in (("scheme", "2019"), ("semester", 9)):
            wanted = (422, {"detail": f"unknown {field}"})
            asked = ask(client, "When is the exam?", **{field: bad})
            sent = client.post("/api/admin/documents", data={**form, field: str(bad)}, files=file)
            edited = client.patch(f"/api/admin/chunks/{piece}", json={field: str(bad)})
            for r in (asked, sent, edited):
                assert (r.status_code, r.json()) == wanted
        assert ask(client, "When is the exam?", scheme="all").status_code == 422
        assert ask(client, "When is the exam?", branch="all").status_code == 422
