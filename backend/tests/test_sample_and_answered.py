import pytest
from test_admin_api import upload
from test_approval import CS5, EC5, EMB, SEM5, make_chunk, make_doc
from test_ask import seed
from test_ask_api import ask, events, make_client
from test_demo_scripts import category_samples, demo, timetable_pdf

from app.audience import Audience
from app.config import load_config
from app.documents.approve import Action, ApproveResult, approve, withdraw
from scripts.demo.load import TIMETABLE_TITLE, load
from tests.replies import found

__all__ = ["category_samples"]


@pytest.fixture
def config():
    return load_config().model_copy(update={"answered_min": 0.72})


def open_question(conn, text, aud, answered_by=None, asked=1, shown="What does the notice say?"):
    return conn.execute(
        "insert into unanswered (question_text, cleaned_text, scheme, semester, branch, "
        "asked_count, answered_by) values (%s, %s, %s, %s, %s, %s, %s) returning id",
        (shown, text, aud.scheme, aud.semester, aud.branch, asked, answered_by),
    ).fetchone()[0]


def answered_by(conn, question):
    return conn.execute("select answered_by from unanswered where id = %s", (question,)).fetchone()[
        0
    ]


def is_sample(pool, document):
    with pool.connection() as c:
        return c.execute("select is_sample from documents where id = %s", (document,)).fetchone()[0]


def test_the_cut_off_for_an_answered_question_is_a_share():
    assert 0 < load_config().answered_min < 1


def test_approval_marks_an_open_question_that_a_new_piece_answers(conn, config):
    question = open_question(conn, "mimsy uniform rule", CS5)
    other = open_question(conn, "borogove canteen menu", CS5)
    doc = make_doc(conn)
    piece = make_chunk(conn, doc, "mimsy uniform rule", SEM5)
    result = approve(conn, EMB, config, doc, [Action(piece, "add")])
    assert answered_by(conn, question) == doc
    assert answered_by(conn, other) is None
    assert result.answered == frozenset({question})
    assert (result.invalidated, result.blocked) == (frozenset(), frozenset())


def test_an_approval_that_answers_nothing_reports_nothing(conn, config):
    doc = make_doc(conn)
    piece = make_chunk(conn, doc, "wabe gyre gimble outgrabe", SEM5)
    result = approve(conn, EMB, config, doc, [Action(piece, "add")])
    assert result == ApproveResult(frozenset(), frozenset())
    assert result.answered == frozenset()


def test_a_piece_that_shares_half_the_words_is_not_enough(conn, config):
    question = open_question(conn, "mimsy uniform rule shoes", CS5)
    doc = make_doc(conn)
    piece = make_chunk(conn, doc, "mimsy uniform canteen menu", SEM5)
    approve(conn, EMB, config, doc, [Action(piece, "add")])
    assert answered_by(conn, question) is None


def test_the_cut_off_comes_from_the_config(conn, config):
    question = open_question(conn, "mimsy uniform rule shoes", CS5)
    doc = make_doc(conn)
    piece = make_chunk(conn, doc, "mimsy uniform canteen menu", SEM5)
    low = config.model_copy(update={"answered_min": 0.45})
    approve(conn, EMB, low, doc, [Action(piece, "add")])
    assert answered_by(conn, question) == doc


def test_only_pieces_of_the_approved_document_count(conn, config):
    older = make_doc(conn, status="approved", title="Older")
    make_chunk(conn, older, "vorpal blade deposit", SEM5, status="approved")
    question = open_question(conn, "vorpal blade deposit", CS5)
    doc = make_doc(conn)
    piece = make_chunk(conn, doc, "wabe gyre gimble", SEM5)
    approve(conn, EMB, config, doc, [Action(piece, "add")])
    assert answered_by(conn, question) is None


def test_only_a_piece_the_student_may_see_counts(conn, config):
    ec = open_question(conn, "slithy viva slot", EC5)
    cs = open_question(conn, "slithy viva slot", CS5)
    third = open_question(conn, "slithy viva slot", Audience("2022", "3", "CS"))
    old = open_question(conn, "slithy viva slot", Audience("2021", "5", "CS"))
    doc = make_doc(conn)
    piece = make_chunk(conn, doc, "slithy viva slot", CS5)
    approve(conn, EMB, config, doc, [Action(piece, "add")])
    assert answered_by(conn, ec) is None
    assert answered_by(conn, third) is None
    assert answered_by(conn, old) is None
    assert answered_by(conn, cs) == doc


def test_a_skipped_piece_marks_nothing(conn, config):
    question = open_question(conn, "tove footer line", CS5)
    doc = make_doc(conn)
    skipped = make_chunk(conn, doc, "tove footer line", SEM5)
    kept = make_chunk(conn, doc, "wabe gyre gimble", SEM5)
    approve(conn, EMB, config, doc, [Action(skipped, "skip"), Action(kept, "add")])
    assert answered_by(conn, question) is None


def test_the_first_document_keeps_the_question(conn, config):
    first = make_doc(conn, status="approved", title="First")
    question = open_question(conn, "rath outgrabe fee", CS5, answered_by=first)
    doc = make_doc(conn)
    piece = make_chunk(conn, doc, "rath outgrabe fee", SEM5)
    result = approve(conn, EMB, config, doc, [Action(piece, "add")])
    assert answered_by(conn, question) == first
    assert result.answered == frozenset()


def test_withdrawing_the_document_opens_its_questions_again(conn, config):
    question = open_question(conn, "jubjub bird permit", CS5)
    doc = make_doc(conn)
    piece = make_chunk(conn, doc, "jubjub bird permit", SEM5)
    approve(conn, EMB, config, doc, [Action(piece, "add")])
    assert answered_by(conn, question) == doc
    kept_doc = make_doc(conn, status="approved", title="Kept")
    kept = open_question(conn, "frumious pass rule", CS5, answered_by=kept_doc)
    withdraw(conn, doc)
    assert answered_by(conn, question) is None
    assert answered_by(conn, kept) == kept_doc


def test_the_unanswered_list_names_the_answering_document(client, pool):
    with pool.connection() as c:
        c.execute("delete from unanswered")
        doc = make_doc(c, status="approved", title="Tulgey notice")
        solved = open_question(c, "tulgey wood entry", CS5, answered_by=doc, asked=9)
        waiting = open_question(c, "bandersnatch refund", CS5, asked=2)
        c.commit()
    rows = client.get("/api/admin/unanswered").json()
    assert [row["id"] for row in rows] == [waiting, solved]
    assert "answered_by" not in rows[0]
    assert rows[1]["answered_by"] == {"id": doc, "title": "Tulgey notice"}


def test_a_question_asked_again_without_an_answer_is_open_again(settings, pool):
    doc, _ = seed(pool, "tumtum canteen opening hours", SEM5, title="Tumtum notice")
    with pool.connection() as c:
        question = open_question(c, "whiffling exam burble", CS5, answered_by=doc)
        c.commit()
    with make_client(settings, pool, []) as client:
        name, data = events(ask(client, "Whiffling exam burble?"))[-1]
    assert (name, data["kind"]) == ("fallback", "not_found")
    with pool.connection() as c:
        row = c.execute(
            "select answered_by, asked_count from unanswered where id = %s", (question,)
        ).fetchone()
    assert row == (None, 2)


def test_upload_stores_the_sample_mark(client, pool):
    plain = upload(client, title="Plain notice").json()["id"]
    marked = upload(client, title="Made-up notice", is_sample="true").json()["id"]
    assert is_sample(pool, plain) is False
    assert is_sample(pool, marked) is True


def test_an_answer_from_a_sample_document_says_so(settings, pool):
    doc, _ = seed(pool, "callooh callay fee counter hours", SEM5, title="Callooh notice")
    with pool.connection() as c:
        c.execute("update documents set is_sample = true where id = %s", (doc,))
        c.commit()
    expected = [
        {"title": "Callooh notice", "issued_on": "2026-12-01", "page_no": 1, "sample": True}
    ]
    with make_client(settings, pool, [found("The counter opens at 9.", 1)]) as client:
        new = events(ask(client, "callooh callay fee counter"))[-1][1]
        saved = events(ask(client, "callooh callay fee counter"))[-1][1]
    assert (new["path"], new["sources"]) == ("new", expected)
    assert (saved["path"], saved["sources"]) == ("exact", expected)


def test_an_answer_from_a_real_document_has_no_sample_mark(settings, pool):
    seed(pool, "chortled beamish hall entry gate", SEM5, title="Beamish notice")
    with make_client(settings, pool, [found("Use gate 2.", 1)]) as client:
        done = events(ask(client, "chortled beamish hall entry"))[-1][1]
    assert done["sources"] == [{"title": "Beamish notice", "issued_on": "2026-12-01", "page_no": 1}]


def test_the_demo_loader_marks_the_circulars_and_not_the_timetable(
    client, pool, tmp_path, category_samples
):
    circular = demo(
        "Manxome fee notice",
        "Ref: EXAM/2026/021\n\nThe manxome late fee is Rs 500 and must be paid by 5 January "
        "at the bursar counter with the receipt kept safe.",
    )
    timetable = tmp_path / "timetable.pdf"
    timetable.write_bytes(timetable_pdf(2))
    load(client, [circular], timetable)
    with pool.connection() as c:
        marks = dict(
            c.execute(
                "select title, is_sample from documents where title = any(%s)",
                (["Manxome fee notice", TIMETABLE_TITLE],),
            ).fetchall()
        )
    assert marks == {"Manxome fee notice": True, TIMETABLE_TITLE: False}
