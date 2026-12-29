import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from app.adapters.fakes import FakeAnswerModel, FakeEmbedder
from app.adapters.ports import ModelCall, ModelError
from app.asking.ask import Asker
from app.asking.cache import AnswerCache, load
from app.asking.events import Event, Path
from app.asking.prompt import reply_schema
from app.asking.retrieve import Hit
from app.asking.store import Asked, Store
from app.audience import Audience
from app.config import load_config
from app.documents.approve import Action, approve
from app.documents.categories import fill_sample_vectors
from app.parts import build_parts
from tests.replies import MISSING, OTHER, blank, found, found_in_row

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
    model = FakeAnswerModel([found("The plinko exam is on 12 January.", 1)])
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
    model = FakeAnswerModel([found("The frabjous late fee is Rs 40.", 1, 2, 3, 4)])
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
        [found("Submit by 5 January.", 1), found("CS students submit by 10 January.", 1, 2)]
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


def set_valid_until(pool, piece, until):
    with pool.connection() as c:
        c.execute("update chunks set valid_until = %s where id = %s", (until, piece))


def make_clocked_asker(pool, settings, config, model):
    parts = replace(build_parts(settings, fake=True), answer_model=model)
    return Asker(pool, parts, config, AnswerCache(100)), parts.clock


def test_an_expired_piece_is_no_longer_searched(pool, settings, config):
    question = "lemur xylophone invigilator"
    seed(pool, "quince mandolin", SEM5)
    _, piece = seed(pool, question, SEM5)
    set_valid_until(pool, piece, datetime(2026, 12, 20, 23, 59, 59, tzinfo=IST))
    model = FakeAnswerModel([found("Divide by ten.", 1)] * 2)
    asker, clock = make_clocked_asker(pool, settings, config, model)
    assert last(run(asker, question, CS5)).data["answer"] == "Divide by ten."
    assert len(model.calls) == 1

    clock.advance(timedelta(days=5))
    event = last(run(asker, question, CS5))
    assert (event.kind, event.data.get("kind")) == ("fallback", "not_found")
    assert len(model.calls) == 1


def test_an_expired_branch_piece_no_longer_hides_the_wider_one(pool, settings, config):
    question = "badger ukulele saffron"
    _, wide = seed(pool, question, SEM5, title="Badger all")
    doc, narrow = seed(pool, question, CS5, "Badger CS", "pending")
    with pool.connection() as c:
        approve(c, EMB, config, doc, [Action(narrow, "replace", wide)])
    set_valid_until(pool, narrow, datetime(2026, 12, 20, 23, 59, 59, tzinfo=IST))
    model = FakeAnswerModel([found("Use door 3.", 1)] * 2)
    asker, clock = make_clocked_asker(pool, settings, config, model)
    before = last(run(asker, question, CS5)).data
    assert [source["title"] for source in before["sources"]] == ["Badger CS"]

    clock.advance(timedelta(days=5))
    after = last(run(asker, question, CS5)).data
    assert [source["title"] for source in after["sources"]] == ["Badger all"]


def test_a_profile_with_only_expired_pieces_has_no_documents(pool, settings, config):
    question = "lynx oboe turmeric"
    student = Audience("2021", "8", "CV")
    _, piece = seed(pool, question, student)
    set_valid_until(pool, piece, datetime(2026, 12, 10, 23, 59, 59, tzinfo=IST))
    model = FakeAnswerModel([found("Room 12.", 1)])
    event = last(run(make_asker(pool, settings, config, model), question, student))
    assert (event.kind, event.data.get("kind")) == ("fallback", "no_documents")
    assert model.calls == []


def test_an_off_topic_question_is_not_listed_when_a_profile_has_no_documents(
    pool, settings, config
):
    question = "Who won the cricket match yesterday?"
    asker = make_asker(pool, settings, config, FakeAnswerModel([]))
    event = last(run(asker, question, Audience("2021", "8", "CV")))
    assert (event.kind, event.data.get("kind")) == ("fallback", "no_documents")
    with pool.connection() as c:
        listed = c.execute(
            "select count(*) from unanswered where question_text = %s", (question,)
        ).fetchone()[0]
    assert listed == 0


def test_a_semester_with_no_documents_says_so(pool, settings, config):
    asker = make_asker(pool, settings, config, FakeAnswerModel([]))
    (event,) = run(asker, "When is the first exam?", Audience("2025", "8", "CS"))
    assert event.kind == "fallback"
    assert event.data["kind"] == "no_documents"
    assert event.data["message"] == (
        "There are no documents for your semester yet. Ask the exam section."
    )
    assert event.data["path"] == "fallback"
    assert kinds(pool, "When is the first exam?") == ["no_documents"]
    assert wanted(pool, "When is the first exam?") == 1


def test_a_model_failure_gives_the_busy_message(pool, settings, config):
    seed(pool, "frabjous calculator rules hall", SEM5)
    asker = make_asker(pool, settings, config, FakeAnswerModel([ModelError("down")]))
    events = run(asker, "frabjous calculator rules", CS5)
    assert events[-1].kind == "fallback"
    assert events[-1].data["kind"] == "error"
    assert events[-1].data["path"] == "error"
    assert events[-1].data["message"] == "The answer service is busy. Try again in a minute."
    assert log_rows(pool, "frabjous calculator rules") == [("error", 1, None)]
    assert kinds(pool, "frabjous calculator rules") == ["error"]
    assert wanted(pool, "frabjous calculator rules") == 0


def test_screened_questions_never_reach_search(pool, settings, config):
    asker = make_asker(pool, settings, config, FakeAnswerModel([]))
    (event,) = run(asker, "hi", CS5)
    assert event.kind == "fallback"
    assert (event.data["kind"], event.data["path"]) == ("greeting", "clarify")
    assert log_rows(pool, "hi")[-1][:2] == ("clarify", 0)
    assert kinds(pool, "hi")[-1] == "greeting"


def test_a_question_about_next_expires_at_midnight(pool, settings, config):
    seed(pool, "zibbet next exam date 4 february", SEM5)
    asker = make_asker(pool, settings, config, FakeAnswerModel([found("4 February.", 1)]))
    done = last(run(asker, "zibbet next exam date", CS5))
    expires = answer_row(pool, done.data["answer_id"])[5]
    assert expires == datetime(2026, 12, 19, 0, 0, tzinfo=IST)


class GatedModel:
    def __init__(self, text):
        self.text = text
        self.count = 0
        self.started = threading.Event()
        self.release = threading.Event()

    def reply(self, system, user, schema, calls):
        calls.append(ModelCall("gated", 1, 1, None))
        self.count += 1
        self.started.set()
        self.release.wait(5)
        return self.text


def test_many_students_asking_at_once_share_one_call(pool, settings, config):
    seed(pool, "jubjub practical exam dates", SEM5)
    model = GatedModel(found("Practicals start on 2 January.", 1))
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


def wait_for_a_blocked_query(pool):
    for _ in range(100):
        with pool.connection() as c:
            if c.execute(
                "select 1 from pg_stat_activity where datname = current_database() "
                "and wait_event_type = 'Lock'"
            ).fetchone():
                return
        time.sleep(0.05)
    raise AssertionError("the second save never waited")


def test_two_branches_saving_the_same_new_question_share_one_answer(
    pool, settings, config, monkeypatch
):
    question = "puffin clarinet cardamom"
    everyone = Audience("all", "all", "all")
    _, piece = seed(pool, question, everyone)
    hit = Hit(piece, question, 1.0, everyone, "Notice", None, 1)
    store = Store(pool, build_parts(settings, fake=True), config, AnswerCache(100))
    inserted, release = threading.Event(), threading.Event()
    add_variant = store._add_variant

    def add_variant_and_wait(*args):
        add_variant(*args)
        inserted.set()
        assert release.wait(10)

    monkeypatch.setattr(store, "_add_variant", add_variant_and_wait)
    vector = EMB.embed_query(question)
    with ThreadPoolExecutor(2) as workers:
        saves = []
        for student in (CS5, EC5):
            asked = Asked(question, question, vector, student, [hit], [])
            saves.append(workers.submit(store.save, asked, [hit], "Pay at gate 9."))
            assert inserted.wait(5)
        try:
            wait_for_a_blocked_query(pool)
        finally:
            release.set()
        first, second = (save.result(10) for save in saves)
    assert first is not None and second == first
    with pool.connection() as c:
        rows = c.execute(
            "select answer_id from question_variants where cleaned_text = %s", (question,)
        ).fetchall()
    assert rows == [(first,)]


def test_an_approval_during_a_load_keeps_the_old_answer_out_of_memory(
    pool, settings, config, monkeypatch
):
    def forgetting(cache):
        def load_then_forget(conn, cleaned):
            answers = load(conn, cleaned)
            cache.forget([answer.id for answer in answers])
            return answers

        return load_then_forget

    question = "marmot bagpipe oregano"
    seed(pool, question, SEM5)
    run(make_asker(pool, settings, config, FakeAnswerModel([found("At 9 am.", 1)])), question, CS5)
    cache = AnswerCache(100)
    monkeypatch.setattr("app.asking.ask.load", forgetting(cache))
    asker = make_asker(pool, settings, config, FakeAnswerModel([]), cache)
    assert last(run(asker, question, CS5)).data["path"] == "exact"
    assert cache.get(question) is None
    monkeypatch.undo()

    question = "gecko bugle paprika"
    seed(pool, question, SEM5)
    cache = AnswerCache(100)
    monkeypatch.setattr("app.asking.store.load", forgetting(cache))
    asker = make_asker(pool, settings, config, FakeAnswerModel([found("At 10 am.", 1)]), cache)
    assert last(run(asker, question, CS5)).data["answer"] == "At 10 am."
    assert cache.get(question) is None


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


MISSING_MESSAGE = "Sorry, I am not sure about this. Please ask the exam section."
OTHER_MESSAGE = "This assistant only answers questions about college exams."


def wanted(pool, question):
    with pool.connection() as c:
        row = c.execute(
            "select asked_count from unanswered where question_text = %s", (question,)
        ).fetchone()
    return row[0] if row else 0


def kinds(pool, question):
    with pool.connection() as c:
        rows = c.execute(
            "select kind from query_log where question_text = %s order by id", (question,)
        ).fetchall()
    return [row[0] for row in rows]


def test_a_question_far_from_every_document_is_not_for_this_assistant(pool, settings, config):
    seed(pool, "canteen menu for the week", SEM5)
    asker = make_asker(pool, settings, config, FakeAnswerModel([]))
    question = "quantum walrus ballet tickets"
    events = run(asker, question, CS5)
    assert [e.kind for e in events] == ["fallback"]
    assert events[0].data == {"kind": "off_topic", "message": OTHER_MESSAGE, "path": "fallback"}
    assert log_rows(pool, question) == [("fallback", 0, None)]
    assert kinds(pool, question) == ["off_topic"]
    assert wanted(pool, question) == 0


@pytest.mark.parametrize(
    "question",
    [
        "quokka exam snacks trolley",
        "quokka hall tickets snacks trolley",
        "Quokka EXAMS, snacks trolley?",
        "quokka reval snacks trolley",
    ],
)
def test_a_question_that_names_exams_is_a_missing_document(pool, settings, config, question):
    seed(pool, "canteen menu for the week", SEM5)
    asker = make_asker(pool, settings, config, FakeAnswerModel([]))
    for count in (1, 2):
        (event,) = run(asker, question, CS5)
        assert event.data == {"kind": "not_found", "message": MISSING_MESSAGE, "path": "fallback"}
        assert wanted(pool, question) == count
    assert kinds(pool, question) == ["not_found", "not_found"]
    assert [row[1] for row in log_rows(pool, question)] == [0, 0]


def test_an_exam_word_inside_another_word_does_not_count(pool, settings, config):
    seed(pool, "canteen menu for the week", SEM5)
    asker = make_asker(pool, settings, config, FakeAnswerModel([]))
    (event,) = run(asker, "quokka example trolley", CS5)
    assert event.data["kind"] == "off_topic"


@pytest.mark.parametrize(
    ("question", "reply", "kind", "asked"),
    [
        ("yonder counter payment steps", MISSING, "not_found", 1),
        ("zephyr counter payment steps", OTHER, "off_topic", 0),
        ("xylem exam payment steps", OTHER, "not_found", 1),
    ],
)
def test_the_model_tells_a_missing_document_from_another_subject(
    pool, settings, config, question, reply, kind, asked
):
    seed(pool, question, SEM5)
    asker = make_asker(pool, settings, config, FakeAnswerModel([reply]))
    (event,) = run(asker, question, CS5)
    message = MISSING_MESSAGE if kind == "not_found" else OTHER_MESSAGE
    assert event.data == {"kind": kind, "message": message, "path": "fallback"}
    assert log_rows(pool, question) == [("fallback", 1, None)]
    assert kinds(pool, question) == [kind]
    assert wanted(pool, question) == asked


@pytest.mark.parametrize(
    ("word", "reply"),
    [
        ("alder", "The fee is Rs 400."),
        ("birch", found("The fee is Rs 400.")),
        ("cedar", found("The fee is Rs 400.", 99)),
        ("maple", found("The fee is Rs 400.", 1)[:-9]),
        ("olive", ""),
    ],
)
def test_a_reply_with_no_usable_source_is_never_shown_or_saved(pool, settings, config, word, reply):
    question = f"{word} snark revaluation fee amount"
    seed(pool, question, SEM5)
    model = FakeAnswerModel([reply, found("It is Rs 400.", 1)])
    asker = make_asker(pool, settings, config, model)
    (event,) = run(asker, question, CS5)
    assert event.kind == "fallback"
    assert (event.data["kind"], event.data["path"]) == ("error", "error")
    assert "400" not in event.data["message"]
    assert log_rows(pool, question) == [("error", 1, None)]
    assert wanted(pool, question) == 0
    second = last(run(asker, question, CS5))
    assert isinstance(second.data["answer_id"], int)


def test_an_answer_reaches_the_student_whole(pool, settings, config):
    seed(pool, "rosewood counter payment steps", SEM5)
    text = "Name the source: the exam notice. Then pay at the counter today. Keep the receipt."
    asker = make_asker(pool, settings, config, FakeAnswerModel([found(text, 1)]))
    events = run(asker, "rosewood counter payment steps", CS5)
    assert [e.kind for e in events] == ["token", "done"]
    assert tokens(events) == last(events).data["answer"] == text
    assert kinds(pool, "rosewood counter payment steps") == [None]


def test_the_format_sent_to_the_model_allows_only_the_pieces_it_got(pool, settings, config):
    for number in ("one", "two", "three"):
        seed(pool, f"teak counter payment steps {number}", SEM5)
    model = FakeAnswerModel([found("Pay at the counter.", 1)])
    asker = make_asker(pool, settings, config, model)
    run(asker, "teak counter payment steps", CS5)
    (call,) = model.calls
    sent = len(re.findall(r'<piece n="', call["user"]))
    assert sent >= 3
    assert call["schema"] == reply_schema(sent)


def test_each_model_call_is_an_event_of_its_question(pool, settings, config):
    class TwoCalls:
        def reply(self, system, user, schema, calls):
            calls.append(ModelCall("main", None, 4001, "ReadTimeout"))
            calls.append(ModelCall("backup", 300, 700, None))
            return found("Pay at the counter.", 1)

    question = "ebony counter payment steps"
    seed(pool, question, SEM5)
    asker = make_asker(pool, settings, config, TwoCalls())
    run(asker, question, CS5)
    run(asker, question, CS5)
    with pool.connection() as c:
        asked = c.execute(
            "select id, model_calls from query_log where question_text = %s order by id",
            (question,),
        ).fetchall()
        rows = c.execute(
            "select outcome, actor_type, target_type, data from events "
            "where event_name = 'model.call' and target_id = any(%s) order by id",
            ([row[0] for row in asked],),
        ).fetchall()
        targets = c.execute(
            "select distinct target_id from events where event_name = 'model.call' "
            "and target_id = any(%s)",
            ([row[0] for row in asked],),
        ).fetchall()
    assert [row[1] for row in asked] == [2, 0]
    assert targets == [(asked[0][0],)]
    assert rows == [
        (
            "failure",
            "system",
            "question",
            {"model": "main", "first_word_ms": None, "total_ms": 4001, "error": "ReadTimeout"},
        ),
        (
            "success",
            "system",
            "question",
            {"model": "backup", "first_word_ms": 300, "total_ms": 700, "error": None},
        ),
    ]


@pytest.fixture
def sample_vectors(pool):
    with pool.connection() as c:
        fill_sample_vectors(c, EMB)
    yield
    with pool.connection() as c:
        c.execute("update category_samples set embedding = null, embedding_model = null")


def test_a_missing_document_question_names_its_topic(pool, settings, config, sample_vectors):
    asker = make_asker(pool, settings, config, FakeAnswerModel([]))
    question = "Where is my exam hall, wattle?"
    for _ in range(2):
        run(asker, question, CS5)
    with pool.connection() as c:
        row = c.execute(
            "select category from unanswered where question_text = %s", (question,)
        ).fetchone()
    assert row == ("Exam day",)


NOT_GIVEN_MESSAGE = "The document does not give this detail. Please ask the exam section."


@pytest.mark.parametrize("question", ["wombat lamp systems exam date", "quoll lamp systems"])
def test_a_blank_in_the_document_is_said_and_listed_and_never_saved(
    pool, settings, config, question
):
    row = "Date: not given; Code: BXX504 & BXX505."
    top = f"{question} {question} {question}"
    seed(pool, f"{top}\n\nDate: Monday; Code: BXX501.\n\n{row}", SEM5)
    model = FakeAnswerModel([blank(row), blank(f" {row.replace('&', '&amp;')}\n")])
    asker = make_asker(pool, settings, config, model)
    for count in (1, 2):
        (event,) = run(asker, question, CS5)
        assert event.data == {
            "kind": "not_given",
            "message": NOT_GIVEN_MESSAGE,
            "path": "fallback",
        }
        assert wanted(pool, question) == count
        assert len(model.calls) == count
    assert kinds(pool, question) == ["not_given", "not_given"]
    assert log_rows(pool, question) == [("fallback", 1, None)] * 2


def test_an_empty_date_of_a_timetable_is_said(pool, settings, config):
    question = "dunnart stone testing exam date"
    row = "Date: not given; Time: 2.00 pm; Exam: BXX502"
    seed(pool, f"{question}\n12-01-2027: BXX501\n{row}", SEM5)
    asker = make_asker(pool, settings, config, FakeAnswerModel([blank(row)]))
    (event,) = run(asker, question, CS5)
    assert event.data["kind"] == "not_given"


@pytest.mark.parametrize("question", ["numbat kite theory exam date", "potoroo kite theory"])
@pytest.mark.parametrize(
    "row",
    [
        "",
        "Date: Monday; Code: BXX501.",
        "Forms are not given on Sunday.",
        "Date: not given; Code: BXX599.",
    ],
)
def test_a_row_without_a_blank_of_the_document_is_a_missing_document(
    pool, settings, config, question, row
):
    text = "Date: Monday; Code: BXX501.\n\nDate: not given; Code: BXX504."
    top = f"{question} {question} {question} {question}"
    seed(pool, f"{top}\n\n{text}\n\nForms are not given on Sunday.", SEM5)
    asker = make_asker(pool, settings, config, FakeAnswerModel([blank(row)]))
    before = wanted(pool, question)
    (event,) = run(asker, question, CS5)
    assert event.data == {"kind": "not_found", "message": MISSING_MESSAGE, "path": "fallback"}
    assert wanted(pool, question) == before + 1


STARS = "Date: not given; Time: 9.30 am; Code: BXX510."
EMPTY = "Date: not given; Time: not given; Code: BXX511."
ASK_SECTION = "Please ask the exam section for the missing detail."


@pytest.mark.parametrize(
    ("number", "row", "value", "answer"),
    [
        (1, STARS, "not given", "The date is not given."),
        (2, STARS, " Not given. ", "It has not been announced yet."),
        (3, STARS, "Date: not given", "No date yet."),
        (4, EMPTY, "not given; not given", "Neither is given."),
        (5, EMPTY, "Date: not given; Time: not given.", "Neither is given."),
        (6, STARS, "not given;", "The date is not given."),
        (7, STARS, "not given\n", "The date is not given."),
        (8, STARS, '"not given"', "The date is not given."),
        (9, EMPTY, "Exam: Date: not given;Time: not given", "Neither is given."),
    ],
)
def test_an_answer_that_only_repeats_a_blank_becomes_the_fixed_message(
    pool, settings, config, number, row, value, answer
):
    question = f"bilby star charts exam {number}"
    seed(pool, f"{question} {question}\n\n{STARS}\n\n{EMPTY}", SEM5)
    model = FakeAnswerModel([found_in_row(row, value, answer, 1)] * 2)
    asker = make_asker(pool, settings, config, model)
    for count in (1, 2):
        (event,) = run(asker, question, CS5)
        assert event.data == {
            "kind": "not_given",
            "message": NOT_GIVEN_MESSAGE,
            "path": "fallback",
        }
        assert wanted(pool, question) == count
        assert len(model.calls) == count
    assert log_rows(pool, question) == [("fallback", 1, None)] * 2


@pytest.mark.parametrize(
    ("number", "value", "answer", "shown"),
    [
        (1, "not given; 9.30 am", "It is at 9.30 am.", f"It is at 9.30 am. {ASK_SECTION}"),
        (2, "Time: 9.30 am; Date: not given", "At 9.30 am.", f"At 9.30 am. {ASK_SECTION}"),
        (3, "not given; 9.30 am", "At 9.30 am. Ask the Exam Section.", None),
        (4, "9.30 am", "It is at 9.30 am.", None),
        (5, "", "It is at 9.30 am.", None),
        (6, "9.30 am, calculators not given", "It is at 9.30 am.", None),
    ],
)
def test_the_exam_section_is_named_once_when_a_part_is_blank(
    pool, settings, config, number, value, answer, shown
):
    question = f"numbat star charts exam {number}"
    seed(pool, f"{question} {question}\n\n{STARS}", SEM5)
    model = FakeAnswerModel([found_in_row(STARS, value, answer, 1)])
    asker = make_asker(pool, settings, config, model)
    shown = shown or answer
    for path in ("new", "exact"):
        events = run(asker, question, CS5)
        assert tokens(events) == shown
        assert last(events).data["answer"] == shown
        assert last(events).data["path"] == path
    assert wanted(pool, question) == 0


@pytest.mark.parametrize(
    ("number", "row"),
    [(1, "Date: not given; Code: BXX599."), (2, ""), (3, "Forms are not given on Sunday.")],
)
def test_a_blank_that_is_not_in_the_document_changes_no_answer(pool, settings, config, number, row):
    question = f"wallaby star charts exam {number}"
    seed(pool, f"{question} {question}\n\n{STARS}\n\nForms are not given on Sunday.", SEM5)
    model = FakeAnswerModel([found_in_row(row, "not given", "It is at 9.30 am.", 1)])
    events = run(make_asker(pool, settings, config, model), question, CS5)
    assert last(events).data["answer"] == "It is at 9.30 am."


@pytest.mark.parametrize(("number", "value"), [(1, ""), (2, "9.30 am"), (3, "not given; 9.30 am")])
def test_a_real_row_without_a_blank_value_is_a_missing_document(
    pool, settings, config, number, value
):
    question = f"quokka star charts exam {number}"
    seed(pool, f"{question} {question}\n\n{STARS}", SEM5)
    asker = make_asker(pool, settings, config, FakeAnswerModel([blank(STARS, value)]))
    (event,) = run(asker, question, CS5)
    assert event.data["kind"] == "not_found"
    assert wanted(pool, question) == 1


@pytest.mark.parametrize(
    ("question", "line", "blanks"),
    [
        ("echidna kiln glazing exam slot", STARS, True),
        ("pangolin harp tuning viva room", "At 9 am.", False),
    ],
)
def test_the_format_asks_for_the_row_only_with_a_blank(
    pool, settings, config, question, line, blanks
):
    seed(pool, f"{question} {question}\n\n{line}", SEM5)
    model = FakeAnswerModel([MISSING])
    run(make_asker(pool, settings, config, model), question, CS5)
    (call,) = model.calls
    count = call["user"].count("<piece ")
    assert call["schema"] == reply_schema(count, blanks)
    assert ("Pottery" in call["system"]) is blanks


def test_a_copy_of_two_rows_counts_when_one_of_them_has_the_blank(pool, settings, config):
    question = "wombat star charts exam pair"
    other = "Date: Monday; Time: 2.00 pm; Code: BXX512."
    seed(pool, f"{question} {question}\n\n{STARS}\n\n{other}", SEM5)
    rows = f"{other}\n{STARS}"
    model = FakeAnswerModel([found_in_row(rows, "Monday; not given", "BXX512 is on Monday.", 1)])
    events = run(make_asker(pool, settings, config, model), question, CS5)
    assert last(events).data["answer"] == f"BXX512 is on Monday. {ASK_SECTION}"
