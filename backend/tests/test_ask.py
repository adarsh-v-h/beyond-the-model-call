import re
import threading
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from app.adapters.fakes import FakeAnswerModel, FakeEmbedder
from app.adapters.ports import ModelError
from app.asking.ask import Asker
from app.asking.cache import AnswerCache
from app.asking.events import Event, Path
from app.audience import Audience
from app.config import load_config
from app.documents.approve import Action, approve
from app.parts import build_parts

EMB = FakeEmbedder()
IST = timezone(timedelta(hours=5, minutes=30))
SEM5 = Audience("2022", "5", "all")
CS5 = Audience("2022", "5", "CS")
EC5 = Audience("2022", "5", "EC")


@pytest.fixture
def config():
    return load_config().model_copy(update={"retrieve_min": 0.55, "similar_question_min": 0.75})


def seed(pool, text, aud, title="Notice", status="approved"):
    with pool.connection() as c:
        doc = c.execute(
            "insert into documents (title, file_path, uploaded_by, issued_on, status) "
            "values (%s, 'x.pdf', 'admin', '2026-12-01', %s) returning id",
            (title, status),
        ).fetchone()[0]
        chunk = c.execute(
            "insert into chunks (document_id, scheme, semester, branch, category, text, page_no, "
            "embedding, embedding_model, status) values (%s, %s, %s, %s, 'Exam day', %s, 1, %s, "
            "%s, %s) returning id",
            (
                doc,
                aud.scheme,
                aud.semester,
                aud.branch,
                text,
                EMB.embed_passages([text])[0],
                EMB.model_name,
                status,
            ),
        ).fetchone()[0]
    return doc, chunk


def make_asker(pool, settings, config, model, cache=None):
    parts = replace(build_parts(settings, fake=True), answer_model=model)
    return Asker(pool, parts, config, cache if cache is not None else AnswerCache(100))


def run(asker, question, aud):
    events = list(asker.ask(question, aud))
    assert all(isinstance(e, Event) for e in events)
    return events


def tokens(events):
    return "".join(e.data["text"] for e in events if e.kind == "token")


def last(events):
    return events[-1]


def log_rows(pool, question):
    with pool.connection() as c:
        return c.execute(
            "select path, model_calls, answer_id from query_log where question_text = %s "
            "order by id",
            (question,),
        ).fetchall()


def answer_row(pool, answer_id):
    with pool.connection() as c:
        return c.execute(
            "select scheme, semester, branch, answer_text, is_valid, expires_at, hit_count "
            "from answers where id = %s",
            (answer_id,),
        ).fetchone()


def test_a_new_question_costs_one_call_and_then_none(pool, settings, config):
    seed(pool, "when is the plinko exam date 12 january", SEM5, title="Plinko notice")
    model = FakeAnswerModel(["The plinko exam is on 12 January.\nSource: 1"])
    asker = make_asker(pool, settings, config, model)
    first = run(asker, "When is the plinko exam date?", CS5)
    assert tokens(first) == "The plinko exam is on 12 January."
    done = last(first)
    assert done.kind == "done"
    assert done.data["answer"] == "The plinko exam is on 12 January."
    assert done.data["path"] == "new"
    assert done.data["sources"] == [
        {"title": "Plinko notice", "issued_on": "2026-12-01", "page_no": 1}
    ]
    answer_id = done.data["answer_id"]
    assert isinstance(answer_id, int)
    assert len(model.calls) == 1
    assert answer_row(pool, answer_id)[:3] == ("2022", "5", "all")

    again = run(asker, "when is the PLINKO exam date", CS5)
    assert [e.kind for e in again] == ["token", "done"]
    assert again[0].data["text"] == "The plinko exam is on 12 January."
    assert (again[1].data["answer_id"], again[1].data["path"]) == (answer_id, "exact")

    restarted = make_asker(pool, settings, config, FakeAnswerModel([]))
    assert last(run(restarted, "When is the plinko exam date", EC5)).data["path"] == "exact"
    assert log_rows(pool, "When is the plinko exam date?") == [("new", 1, answer_id)]
    assert log_rows(pool, "when is the PLINKO exam date") == [("exact", 0, answer_id)]
    assert answer_row(pool, answer_id)[6] == 2


def test_a_page_is_named_once_when_two_of_its_pieces_are_used(pool, settings, config):
    doc, first_piece = seed(pool, "frabjous exam late fee date one", SEM5, title="Frabjous notice")
    _, second_piece = seed(pool, "frabjous exam late fee date two", SEM5)
    _, third_piece = seed(pool, "frabjous exam late fee date", SEM5)
    _, other_piece = seed(pool, "frabjous exam late fee date three", SEM5, title="Frabjous annex")
    pieces = [first_piece, second_piece, third_piece, other_piece]
    with pool.connection() as c:
        for piece, page in ((first_piece, 2), (second_piece, 1), (third_piece, 2)):
            c.execute(
                "update chunks set document_id = %s, page_no = %s where id = %s", (doc, page, piece)
            )
    expected = [
        {"title": "Frabjous notice", "issued_on": "2026-12-01", "page_no": 2},
        {"title": "Frabjous notice", "issued_on": "2026-12-01", "page_no": 1},
        {"title": "Frabjous annex", "issued_on": "2026-12-01", "page_no": 1},
    ]
    model = FakeAnswerModel(["The frabjous late fee is Rs 40.\nSource: 1, 2, 3, 4"])
    asker = make_asker(pool, settings, config, model)
    question = "frabjous exam late fee date"
    new = last(run(asker, question, SEM5)).data
    assert (new["path"], new["sources"]) == ("new", expected)

    restarted = make_asker(pool, settings, config, FakeAnswerModel([]))
    for _ in range(2):
        saved = last(run(restarted, question, SEM5)).data
        assert (saved["path"], saved["sources"]) == ("exact", expected)

    with pool.connection() as c:
        stored = c.execute(
            "select chunk_id from answer_sources where answer_id = %s order by chunk_id",
            (new["answer_id"],),
        ).fetchall()
    assert [row[0] for row in stored] == sorted(pieces)


def test_a_branch_document_takes_over_for_that_branch_only(pool, settings, config):
    seed(pool, "gromble project submission date 5 january", SEM5, title="Gromble all")
    model = FakeAnswerModel(
        ["Submit by 5 January.\nSource: 1", "CS students submit by 10 January.\nSource: 1, 2"]
    )
    cache = AnswerCache(100)
    asker = make_asker(pool, settings, config, model, cache)
    shared = last(run(asker, "gromble project submission date", CS5)).data["answer_id"]

    doc, cs_piece = seed(
        pool, "gromble project submission date 10 january", CS5, "Gromble CS", "pending"
    )
    with pool.connection() as c:
        result = approve(c, EMB, config, doc, [Action(cs_piece, "add")])
    assert result.blocked == frozenset({shared})
    cache.forget(result.invalidated | result.blocked)

    cs = last(run(asker, "gromble project submission date", CS5))
    assert cs.data["path"] == "new"
    assert cs.data["answer_id"] != shared
    assert answer_row(pool, cs.data["answer_id"])[:3] == ("2022", "5", "CS")

    ec = last(run(asker, "gromble project submission date", EC5))
    assert (ec.data["path"], ec.data["answer_id"]) == ("exact", shared)
    assert len(model.calls) == 2


def test_nothing_relevant_gives_the_fallback_without_a_call(pool, settings, config):
    seed(pool, "canteen menu for the week", SEM5)
    asker = make_asker(pool, settings, config, FakeAnswerModel([]))
    question = "quantum walrus ballet tickets"
    events = run(asker, question, CS5)
    assert [e.kind for e in events] == ["fallback"]
    assert events[0].data == {
        "kind": "not_found",
        "message": "I could not find this in the exam documents. Ask the exam section.",
        "path": "fallback",
    }
    run(asker, question, CS5)
    with pool.connection() as c:
        count = c.execute(
            "select asked_count from unanswered where question_text = %s and branch = 'CS'",
            (question,),
        ).fetchone()[0]
    assert count == 2
    assert log_rows(pool, question) == [("fallback", 0, None), ("fallback", 0, None)]


def test_a_semester_with_no_documents_says_so(pool, settings, config):
    asker = make_asker(pool, settings, config, FakeAnswerModel([]))
    (event,) = run(asker, "When is the first exam?", Audience("2025", "8", "CS"))
    assert event.kind == "fallback"
    assert event.data["kind"] == "no_documents"
    assert event.data["message"] == (
        "There are no documents for your semester yet. Ask the exam section."
    )
    assert event.data["path"] == "fallback"


def test_not_found_from_the_model_is_never_shown_or_saved(pool, settings, config):
    seed(pool, "yonder hall ticket download steps", SEM5)
    model = FakeAnswerModel(["NOT_FOUND"])
    asker = make_asker(pool, settings, config, model)
    question = "yonder hall ticket download"
    events = run(asker, question, CS5)
    assert [e.kind for e in events] == ["fallback"]
    assert events[0].data["kind"] == "not_found"
    assert log_rows(pool, question) == [("fallback", 1, None)]


def test_a_not_found_with_more_words_is_never_shown(pool, settings, config):
    seed(pool, "callooh hall ticket reprint steps", SEM5)
    asker = make_asker(
        pool, settings, config, FakeAnswerModel(["NOT_FOUND. The pieces do not say."])
    )
    events = run(asker, "callooh hall ticket reprint", CS5)
    assert [e.kind for e in events] == ["fallback"]


def test_a_model_failure_gives_the_busy_message(pool, settings, config):
    seed(pool, "frabjous calculator rules hall", SEM5)
    asker = make_asker(pool, settings, config, FakeAnswerModel([ModelError("down")]))
    events = run(asker, "frabjous calculator rules", CS5)
    assert events[-1].kind == "fallback"
    assert events[-1].data["kind"] == "error"
    assert events[-1].data["path"] == "error"
    assert events[-1].data["message"] == "The answer service is busy. Try again in a minute."
    assert log_rows(pool, "frabjous calculator rules") == [("error", 1, None)]


def test_an_answer_without_a_source_is_shown_but_not_saved(pool, settings, config):
    seed(pool, "snark revaluation fee amount", SEM5)
    model = FakeAnswerModel(["It is Rs 400.", "It is Rs 400.\nSource: 1"])
    asker = make_asker(pool, settings, config, model)
    first = last(run(asker, "snark revaluation fee amount", CS5))
    assert (first.kind, first.data["answer_id"], first.data["path"]) == ("done", None, "new")
    assert first.data["answer"] == "It is Rs 400."
    second = last(run(asker, "snark revaluation fee amount", CS5))
    assert isinstance(second.data["answer_id"], int)
    assert len(model.calls) == 2


def test_screened_questions_never_reach_search(pool, settings, config):
    asker = make_asker(pool, settings, config, FakeAnswerModel([]))
    (event,) = run(asker, "hi", CS5)
    assert event.kind == "fallback"
    assert (event.data["kind"], event.data["path"]) == ("greeting", "clarify")
    assert log_rows(pool, "hi")[-1][:2] == ("clarify", 0)


def test_the_first_twelve_characters_are_held_back(pool, settings, config):
    seed(pool, "borogove late fee amount", SEM5)
    asker = make_asker(pool, settings, config, FakeAnswerModel(["Rs 500 only.\nSource: 1"]))
    events = run(asker, "borogove late fee amount", CS5)
    first_token = next(e for e in events if e.kind == "token")
    assert len(first_token.data["text"]) >= 12


def test_a_question_about_next_expires_at_midnight(pool, settings, config):
    seed(pool, "zibbet next exam date 4 february", SEM5)
    asker = make_asker(pool, settings, config, FakeAnswerModel(["4 February.\nSource: 1"]))
    done = last(run(asker, "zibbet next exam date", CS5))
    expires = answer_row(pool, done.data["answer_id"])[5]
    assert expires == datetime(2026, 12, 19, 0, 0, tzinfo=IST)


class GatedModel:
    def __init__(self, reply):
        self.reply = reply
        self.count = 0
        self.started = threading.Event()
        self.release = threading.Event()

    def stream(self, system, user, calls):
        calls.append("gated")
        self.count += 1
        self.started.set()
        self.release.wait(5)
        yield self.reply


def test_many_students_asking_at_once_share_one_call(pool, settings, config):
    seed(pool, "jubjub practical exam dates", SEM5)
    model = GatedModel("Practicals start on 2 January.\nSource: 1")
    asker = make_asker(pool, settings, config, model)
    question = "jubjub practical exam dates"
    results = {}

    def ask(name):
        results[name] = list(asker.ask(question, CS5))

    first = threading.Thread(target=ask, args=("first",))
    first.start()
    assert model.started.wait(5)
    second = threading.Thread(target=ask, args=("second",))
    second.start()
    time.sleep(1.0)
    model.release.set()
    first.join(10)
    second.join(10)
    assert model.count == 1
    ids = {results[n][-1].data["answer_id"] for n in ("first", "second")}
    assert len(ids) == 1 and None not in ids
    assert [e.kind for e in results["second"]] == ["token", "done"]
    assert results["second"][0].data["text"] == "Practicals start on 2 January."
    assert results["second"][-1].data["path"] == "new"
    assert sorted(r[1] for r in log_rows(pool, question)) == [0, 1]


@pytest.mark.parametrize(
    ("word", "reply", "answer"),
    [
        ("alder", "Rs 500 for each late form.\nSource: 1", "Rs 500 for each late form."),
        ("birch", "Pay Rs 500 at the office. Source: 1", "Pay Rs 500 at the office."),
        (
            "cedar",
            "Name the source: the exam notice. Then pay.\n\nSource: 1",
            "Name the source: the exam notice. Then pay.",
        ),
        ("maple", "Rs 5.\nSource: 1", "Rs 5."),
        ("olive", "Pay at the office and name the source", "Pay at the office and name the source"),
    ],
)
def test_the_streamed_text_is_the_answer_without_the_source_line(
    pool, settings, config, word, reply, answer
):
    seed(pool, f"{word} counter payment steps", SEM5)
    asker = make_asker(pool, settings, config, FakeAnswerModel([reply]))
    events = run(asker, f"{word} counter payment steps", CS5)
    assert last(events).data["answer"] == answer
    assert tokens(events) == answer
    assert "Source: 1" not in tokens(events)
    if len(answer) > 24:
        assert sum(e.kind == "token" for e in events) > 1


def test_the_same_gap_typed_differently_counts_as_one_question(pool, settings, config):
    asker = make_asker(pool, settings, config, FakeAnswerModel([]))
    for question in (
        "When is the wumpus Reval?",
        "when is the  wumpus revaluation",
        "When is the wumpus reval??",
    ):
        run(asker, question, CS5)
    with pool.connection() as c:
        rows = c.execute(
            "select question_text, cleaned_text, asked_count from unanswered "
            "where question_text ilike '%wumpus%'"
        ).fetchall()
    assert rows == [("When is the wumpus Reval?", "when is the wumpus revaluation", 3)]


def test_the_paths_in_code_are_the_paths_the_log_allows(pool):
    with pool.connection() as c:
        (rule,) = c.execute(
            "select pg_get_constraintdef(oid) from pg_constraint "
            "where conrelid = 'query_log'::regclass and contype = 'c' "
            "and pg_get_constraintdef(oid) like '%path%'"
        ).fetchone()
    assert set(re.findall(r"'(\w+)'", rule)) == {path.value for path in Path}


def test_text_that_looks_like_a_source_is_sent_before_the_reply_ends(pool, settings, config):
    seed(pool, "rosewood counter payment steps", SEM5)
    reply = "Name the source: the exam notice. Then pay at the counter today.\n\nSource: 1"
    asker = make_asker(pool, settings, config, FakeAnswerModel([reply]))
    events = run(asker, "rosewood counter payment steps", CS5)
    texts = [e.data["text"] for e in events if e.kind == "token"]
    assert "the exam notice" in "".join(texts[:-2])
