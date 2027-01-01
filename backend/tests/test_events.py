import pytest
from psycopg.errors import CheckViolation
from test_admin_api import upload
from test_ask import CS5, SEM5, seed
from test_ask_api import ask, events, make_client

from tests.replies import found


def log(pool, name, target=None):
    with pool.connection() as c:
        return c.execute(
            "select outcome, actor_type, target_type, target_id, data from events "
            "where event_name = %s and target_id is not distinct from %s order by id",
            (name, target),
        ).fetchall()


def count(pool):
    with pool.connection() as c:
        return c.execute("select count(*) from events").fetchone()[0]


def approve_body(piece, action="add", target=None):
    return {"actions": [{"chunk_id": piece, "action": action, "target_id": target}]}


def test_an_upload_is_logged(client, pool):
    created = upload(client, title="Event upload").json()
    assert log(pool, "document.upload", created["id"]) == [
        (
            "success",
            "admin",
            "document",
            created["id"],
            {"title": "Event upload", "pieces": created["pieces"]},
        )
    ]


def test_a_refused_upload_is_logged_with_its_reason(client, pool):
    before = log(pool, "document.upload")
    assert upload(client, data=b"not a pdf", name="notes.txt").status_code == 415
    added = log(pool, "document.upload")[len(before) :]
    assert added == [("failure", "admin", "document", None, {"reason": "unsupported file"})]


def test_a_piece_edit_is_logged_without_its_text(client, pool):
    doc = upload(client).json()["id"]
    piece = client.get(f"/api/admin/documents/{doc}").json()["pieces"][0]["id"]
    body = {"text": "Phones are banned.", "branch": "CS"}
    assert client.patch(f"/api/admin/chunks/{piece}", json=body).status_code == 200
    assert log(pool, "piece.edit", piece) == [
        ("success", "admin", "piece", piece, {"fields": ["branch", "text"]})
    ]


def test_a_past_valid_until_is_refused_and_logged(client, pool):
    doc = upload(client).json()["id"]
    piece = client.get(f"/api/admin/documents/{doc}").json()["pieces"][0]["id"]
    url = f"/api/admin/chunks/{piece}"
    r = client.patch(url, json={"valid_until": "2026-12-17"})
    assert (r.status_code, r.json()) == (422, {"detail": "valid_until is in the past"})
    assert log(pool, "piece.edit", piece) == [
        ("failure", "admin", "piece", piece, {"reason": "valid_until is in the past"})
    ]
    assert client.patch(url, json={"valid_until": "2026-12-18"}).status_code == 200


def test_approve_withdraw_and_restore_are_logged_with_the_answers_they_clear(settings, pool):
    seed(pool, "wombat burrow cubicle plan", SEM5)
    doc, piece = seed(pool, "wombat burrow cubicle plan b", CS5, "Wombat CS", "pending")
    with make_client(settings, pool, [found("Hall A.", 1)]) as client:
        answer = events(ask(client, "wombat burrow cubicle"))[-1][1]["answer_id"]
        path = f"/api/admin/documents/{doc}"
        approved = client.post(f"{path}/approve", json=approve_body(piece)).json()
        assert answer in approved["blocked"]
        assert log(pool, "document.approve", doc) == [
            (
                "success",
                "admin",
                "document",
                doc,
                {
                    "actions": {"add": 1},
                    "answered": [],
                    "cleared": approved["invalidated"],
                    "blocked": approved["blocked"],
                },
            )
        ]
        withdrawn = client.post(f"{path}/withdraw").json()
        assert log(pool, "document.withdraw", doc) == [
            (
                "success",
                "admin",
                "document",
                doc,
                {"cleared": withdrawn["invalidated"], "blocked": withdrawn["blocked"]},
            )
        ]
        assert client.post(f"{path}/restore").json() == {"pieces": 1}
        assert log(pool, "document.restore", doc) == [
            ("success", "admin", "document", doc, {"pieces": 1})
        ]


def test_the_actions_of_an_approval_are_counted(client, pool):
    doc, first = seed(pool, "numbat exam rule one", SEM5, status="pending")
    _, second = seed(pool, "numbat exam rule two", SEM5, status="pending")
    _, third = seed(pool, "numbat exam rule three", SEM5, status="pending")
    with pool.connection() as c:
        c.execute("update chunks set document_id = %s where id = any(%s)", (doc, [second, third]))
    actions = [(first, "add"), (second, "skip"), (third, "add")]
    body = {"actions": [{"chunk_id": piece, "action": action} for piece, action in actions]}
    assert client.post(f"/api/admin/documents/{doc}/approve", json=body).status_code == 200
    ((*_, data),) = log(pool, "document.approve", doc)
    assert data["actions"] == {"add": 2, "skip": 1}


def test_an_approval_logs_the_open_questions_it_answers(client, pool):
    doc, piece = seed(pool, "quokka revaluation fee notice", SEM5, status="pending")
    with pool.connection() as c:
        ids = [
            c.execute(
                "insert into unanswered (question_text, cleaned_text, scheme, semester, branch) "
                "values (%s, %s, '2022', '5', %s) returning id",
                (f"{text.capitalize()}?", text, branch),
            ).fetchone()[0]
            for branch in ("CS", "EC", "ME", "CV")
            for text in ("quokka revaluation fee notice", "bilby canteen opening hours")
        ]
    body = approve_body(piece)
    assert client.post(f"/api/admin/documents/{doc}/approve", json=body).status_code == 200
    ((*_, data),) = log(pool, "document.approve", doc)
    assert data["answered"] == [
        {"id": question, "question": "Quokka revaluation fee notice?"}
        for question in sorted(ids[::2])
    ]
    with pool.connection() as c:
        left = [row[0] for row in c.execute("select id from unanswered where id = any(%s)", (ids,))]
    assert sorted(left) == sorted(ids[1::2])


@pytest.mark.parametrize("action", ["approve", "withdraw", "restore"])
def test_a_refused_document_action_is_logged_with_its_reason(client, pool, action):
    target = {"approve": 999991, "withdraw": 999992, "restore": 999993}[action]
    body = {"json": {"actions": []}} if action == "approve" else {}
    r = client.post(f"/api/admin/documents/{target}/{action}", **body)
    assert r.status_code == 404
    assert log(pool, f"document.{action}", target) == [
        ("failure", "admin", "document", target, {"reason": "document not found"})
    ]


def test_a_refused_piece_edit_is_logged(client, pool):
    r = client.patch("/api/admin/chunks/999994", json={"branch": "CS"})
    assert r.status_code == 404
    assert log(pool, "piece.edit", 999994) == [
        ("failure", "admin", "piece", 999994, {"reason": r.json()["detail"]})
    ]


def test_answer_edits_and_reports_are_logged(settings, pool):
    seed(pool, "dugong exam scribe steps", SEM5)
    with make_client(settings, pool, [found("Ask the office.", 1)]) as client:
        answer = events(ask(client, "dugong exam scribe steps"))[-1][1]["answer_id"]
        report = f"/api/answers/{answer}/report"
        for session in ("session-d1", "session-d1", "session-d2"):
            client.post(report, json={"session_id": session})
        assert log(pool, "answer.report", answer) == [
            ("success", "student", "answer", answer, {"reports": 1}),
            ("success", "student", "answer", answer, {"reports": 2}),
        ]
        path = f"/api/admin/answers/{answer}"
        client.patch(path, json={"answer_text": "Ask the principal."})
        client.patch(path, json={"is_valid": False})
        client.patch(path, json={"is_valid": True})
    for name in ("answer.edit", "answer.hide", "answer.mark_correct"):
        assert log(pool, name, answer) == [("success", "admin", "answer", answer, {})]


def test_finishing_a_missing_question_is_logged(settings, pool):
    with make_client(settings, pool, []) as client:
        for _ in range(2):
            ask(client, "kakapo exam perch colour")
        row = next(
            u
            for u in client.get("/api/admin/unanswered").json()
            if u["question_text"] == "kakapo exam perch colour"
        )
        path = f"/api/admin/unanswered/{row['id']}"
        assert client.delete(path).status_code == 204
        assert client.delete(path).status_code == 404
    assert log(pool, "unanswered.done", row["id"]) == [
        ("success", "admin", "question", row["id"], {"asked_count": 2})
    ]


def test_reading_lists_and_bad_requests_log_nothing(client, pool):
    doc = upload(client).json()["id"]
    piece = client.get(f"/api/admin/documents/{doc}").json()["pieces"][0]["id"]
    before = count(pool)
    for path in ("documents", f"documents/{doc}", "unanswered", "answers"):
        assert client.get(f"/api/admin/{path}").status_code == 200
    assert client.patch("/api/admin/answers/999999", json={"is_valid": True}).status_code == 404
    assert client.patch(f"/api/admin/chunks/{piece}", json={"scheme": "2019"}).status_code == 422
    report = {"json": {"session_id": "session-n1"}}
    assert client.post("/api/answers/999999/report", **report).status_code == 404
    assert upload(client, data=b"x" * (20 * 1024 * 1024 + 1)).status_code == 422
    assert count(pool) == before


def test_every_refusal_of_a_document_action_counts_not_only_a_missing_one(client, pool):
    doc = upload(client).json()["id"]
    path = f"/api/admin/documents/{doc}"
    assert client.post(f"{path}/approve", json={"actions": []}).status_code == 422
    assert client.post(f"{path}/restore").status_code == 409
    for name, reason in (
        ("document.approve", "every pending piece needs one action"),
        ("document.restore", "document is not withdrawn"),
    ):
        assert log(pool, name, doc) == [("failure", "admin", "document", doc, {"reason": reason})]


def test_an_action_whose_event_cannot_be_written_does_not_happen(settings, pool):
    doc, _ = seed(pool, "pangolin exam locker rule", SEM5)
    with pool.connection() as c:
        c.execute(
            "alter table events add constraint no_withdraw "
            "check (event_name <> 'document.withdraw') not valid"
        )
    try:
        with make_client(settings, pool, []) as client, pytest.raises(CheckViolation):
            client.post(f"/api/admin/documents/{doc}/withdraw")
    finally:
        with pool.connection() as c:
            c.execute("alter table events drop constraint no_withdraw")
    with pool.connection() as c:
        row = c.execute("select status from documents where id = %s", (doc,)).fetchone()
    assert row == ("approved",)
