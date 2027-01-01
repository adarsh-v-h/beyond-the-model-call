import math
import time
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
import yaml
from pydantic import ValidationError

from app.adapters.fakes import FakeAnswerModel, FakeEmbedder
from app.adapters.ports import EMBEDDING_DIM
from app.asking.retrieve import question_words, search
from app.audience import Audience
from app.config import DEFAULT_PATH, Config, load_config
from scripts.eval.blanks import verdict
from tests.replies import found
from tests.test_ask import CS5, EC5, SEM5, answer_row, last, make_asker, run, seed

MODEL = "word-search-model"
NOW = datetime(2027, 1, 1, 6, 0, tzinfo=UTC)
ALL_STUDENTS = Audience("all", "all", "all")
QUESTION = np.eye(EMBEDDING_DIM, dtype=np.float32)[0]


def near(score):
    vector = np.zeros(EMBEDDING_DIM, dtype=np.float32)
    vector[0], vector[1] = score, math.sqrt(1 - score**2)
    return vector


@pytest.fixture
def config():
    return load_config().model_copy(
        update={"retrieve_min": 0.55, "top_k": 10, "word_k": 3, "word_match_min": 0.3}
    )


@pytest.fixture
def put(conn):
    document = conn.execute(
        "insert into documents (title, file_path, uploaded_by, status) "
        "values ('Time table', 'x.pdf', 'admin', 'approved') returning id"
    ).fetchone()[0]

    def add(text, score, audience=SEM5, status="approved", until=None, model=MODEL):
        return conn.execute(
            "insert into chunks (document_id, scheme, semester, branch, category, text, page_no, "
            "embedding, embedding_model, status, valid_until) "
            "values (%s, %s, %s, %s, 'Exam day', %s, 1, %s, %s, %s, %s) returning id",
            (
                document,
                audience.scheme,
                audience.semester,
                audience.branch,
                text,
                near(score),
                model,
                status,
                until,
            ),
        ).fetchone()[0]

    return add


@pytest.fixture
def ask(conn, config):
    def look(question, student=CS5, **changed):
        return search(
            conn,
            QUESTION,
            question_words(question),
            student,
            MODEL,
            config.model_copy(update=changed),
            NOW,
        )

    return look


def ids(result):
    return [hit.chunk_id for hit in result.hits]


def crowd(put, count=10, score=0.9):
    return [put(f"Hall rule number {n}", score - n / 1000) for n in range(count)]


@pytest.mark.parametrize(
    ("question", "words"),
    [
        ("When is the BCS501 exam?", ["bcs501", "exam", "the", "when"]),
        ("exam EXAM Exam", ["exam"]),
        ("1BEIT105/205, BCS-501", ["1beit105", "205", "501", "bcs"]),
        ("\uff22\uff23\uff33\uff15\uff10\uff11", ["bcs501"]),
        ("is it ok", []),
        ("", []),
        ("\U0001f600 \u0caa\u0cb0\u0cc0\u0c95\u0ccd\u0cb7\u0cc6", []),
        ("arrear date", ["backlog", "date"]),
        ("zebra apple", ["apple", "zebra"]),
    ],
)
def test_the_words_of_a_question(question, words):
    assert question_words(question) == words


def test_a_subject_code_is_found_behind_ten_closer_parts(put, ask):
    closer = crowd(put)
    code = put("Subject codes: 1BEIT105/205 1BEBT105/205; Date: 28-01-2027.", 0.6)
    result = ask("When is the 1beit105 exam?")
    assert sorted(ids(result)) == sorted([*closer, code])


def test_the_search_by_meaning_stays_as_it_was(put, ask):
    parts = [put(f"Hall rule number {n}", 0.9 - n / 100) for n in range(12)]
    assert ids(ask("qqqq")) == parts[:10]
    assert ids(ask("")) == parts[:10]
    assert ids(ask("", top_k=2)) == parts[:2]
    assert ids(ask("", retrieve_min=0.855)) == parts[:5]


def test_at_most_word_k_parts_are_added(put, ask):
    closer = crowd(put)
    worded = [put(f"The sundial room {n}", 0.6) for n in range(5)]
    assert sorted(ids(ask("sundial"))) == sorted([*closer, *worded[:3]])
    assert sorted(ids(ask("sundial", word_k=1))) == sorted([*closer, worded[0]])
    assert ids(ask("sundial", word_k=0)) == closer


def test_a_part_found_both_ways_is_sent_once_and_takes_no_extra_place(put, ask):
    both = put("The sundial room is open", 0.95)
    closer = crowd(put, 9)
    worded = [put(f"The sundial room {n}", 0.6) for n in range(3)]
    assert sorted(ids(ask("sundial"))) == sorted([both, *closer, *worded])


@pytest.mark.parametrize(
    "text", ["BCS502 Networks", "BCS5010 Networks", "XBCS501 Networks", "BCS Networks"]
)
def test_a_code_matches_only_the_same_code(put, ask, text):
    closer = crowd(put)
    put(text, 0.6)
    assert ids(ask("bcs501")) == closer


@pytest.mark.parametrize(
    "typed", ["comunicative", "communciative", "communicatlve", "communnicative"]
)
def test_a_misspelled_name_is_found(put, ask, typed):
    closer = crowd(put)
    name = put("Subject: Communicative Writing; Date: 04-02-2027.", 0.6)
    put("Subject: Geology; Date: 05-02-2027.", 0.6)
    assert sorted(ids(ask(typed))) == sorted([*closer, name])


def test_the_needed_likeness_comes_from_the_config(put, ask):
    closer = crowd(put)
    put("Subject: Communicative Writing", 0.6)
    assert ids(ask("comunicative", word_match_min=1.0)) == closer


def test_a_word_inside_a_longer_word_with_a_digit_is_no_match(put, ask):
    closer = crowd(put)
    put("Room sundial2 is open", 0.6)
    assert ids(ask("sundial")) == closer


def test_grammar_words_find_nothing(put, ask):
    closer = crowd(put)
    put("When the results are out, what is there for you", 0.6)
    assert ids(ask("when is the what for")) == closer


def test_a_rare_word_counts_more_than_common_ones(put, ask):
    closer = [put(f"Exam timetable of the college, page {n}", 0.9) for n in range(10)]
    for n in range(6):
        put(f"Exam timetable of the college, annex {n}", 0.7)
    rare = put("The quokka paper", 0.6)
    assert set(ids(ask("quokka exam timetable college", word_k=1))) == {*closer, rare}


def test_a_better_match_of_a_word_comes_first(put, ask):
    closer = crowd(put)
    put("Subject: Communication communicating communicator", 0.7)
    exact = put("Subject: Communicative", 0.6)
    assert set(ids(ask("communicative", word_k=1))) == {*closer, exact}


def test_words_never_open_the_gate(put, ask):
    put("The BCS501 exam", 0.54)
    put("The BCS501 exam again", 0.3)
    result = ask("BCS501 exam")
    assert result.hits == []
    assert result.best_score == pytest.approx(0.54, abs=1e-3)


def test_a_part_found_by_words_needs_no_meaning_score(put, ask):
    close = put("Hall rules", 0.8)
    put("Seating plan", 0.5)
    worded = put("The sundial room", 0.2)
    assert sorted(ids(ask("sundial"))) == [close, worded]


def test_a_part_just_under_the_limit_can_still_come_in_by_words(put, ask):
    close = put("Hall rules", 0.8)
    worded = put("The sundial room", 0.5)
    assert sorted(ids(ask("sundial"))) == [close, worded]


def test_the_best_score_is_the_one_by_meaning(put, ask):
    put("Hall rules", 0.8)
    put("The sundial room sundial", 0.6)
    assert ask("sundial").best_score == pytest.approx(0.8, abs=1e-3)


def test_no_parts_at_all(ask):
    result = ask("BCS501 exam")
    assert (result.best_score, result.hits) == (None, [])


@pytest.mark.parametrize(
    "hidden",
    [
        {"audience": Audience("2022", "5", "EC")},
        {"audience": Audience("2022", "3", "all")},
        {"audience": Audience("2021", "5", "all")},
        {"status": "pending"},
        {"status": "replaced"},
        {"status": "withdrawn"},
        {"until": NOW - timedelta(minutes=1)},
        {"model": "another-model"},
    ],
)
def test_words_never_show_a_part_the_student_may_not_see(put, ask, hidden):
    closer = crowd(put, 2)
    put("The secret sundial room", 0.6, **hidden)
    assert ids(ask("sundial")) == closer


def test_words_never_show_a_part_that_a_newer_one_hides(put, ask, conn):
    closer = crowd(put, 2)
    old = put("The sundial room at 9", 0.6, ALL_STUDENTS)
    new = put("The sundial room at 10", 0.6, CS5)
    conn.execute(
        "insert into chunk_overrides (old_chunk_id, new_chunk_id) values (%s, %s)", (old, new)
    )
    assert sorted(ids(ask("sundial", CS5))) == sorted([*closer, new])
    assert sorted(ids(ask("sundial", EC5))) == sorted([*closer, old])


def test_hidden_parts_do_not_change_how_rare_a_word_is(put, ask):
    closer = crowd(put)
    rare = put("The quokka paper", 0.6)
    for n in range(4):
        put(f"The numbat paper {n}", 0.6)
    for n in range(30):
        put(f"quokka {n}", 0.6, EC5)
    assert set(ids(ask("quokka numbat", word_k=1))) == {*closer, rare}


@pytest.mark.parametrize(("close", "hidden", "winner"), [(10, 0, "echidna"), (1, 30, "quokka")])
def test_points_follow_the_visible_parts_and_add_up(put, ask, close, hidden, winner):
    closer = crowd(put, close)
    parts = {"quokka": put("The quokka paper", 0.5)}
    parts["echidna"] = put("The echidna wallaby paper 0", 0.5)
    for n in range(1, 4):
        put(f"The echidna wallaby paper {n}", 0.5)
    for n in range(hidden):
        put(f"Hidden hall {n}", 0.5, EC5)
    assert set(ids(ask("quokka echidna wallaby", word_k=1))) == {*closer, parts[winner]}


def test_rows_with_the_same_name_come_first_and_together(put, ask):
    closer = crowd(put, 8, 0.7)
    lowest = put("Fee list", 0.56)
    first = put("Code: BXA101; Subject: Stone Craft; Date: 12-01-2027.", 0.69)
    second = put("Code: BXA201; Subject: Stone Craft; Date: 14-01-2027.", 0.6)
    order = ids(ask("When is the Stone Craft exam?", top_k=20))
    assert order == [first, second, *closer, lowest]


@pytest.mark.parametrize("words_first", [False, True])
def test_the_order_weighs_meaning_and_words_the_same(put, ask, words_first):
    texts = [("Hall rules", 0.9), ("The sundial room", 0.6)]
    outer = [put(*text) for text in (reversed(texts) if words_first else texts)]
    middle = put("The sundial hall", 0.8)
    put("Old notes", 0.1)
    result = ask("sundial")
    assert ids(result) == [middle, *outer]
    assert result.best_score == pytest.approx(0.9, abs=1e-3)


def test_equal_parts_come_in_the_order_they_were_stored(put, ask):
    parts = [put("The same rule", 0.8) for _ in range(4)]
    assert ids(ask("rule")) == parts
    assert ids(ask("qqqq")) == parts


def test_a_hit_keeps_what_the_answer_needs(put, ask):
    put("Hall rules", 0.8)
    worded = put("The sundial room", 0.6, CS5)
    hit = next(hit for hit in ask("sundial").hits if hit.chunk_id == worded)
    assert (hit.text, hit.audience, hit.title, hit.page_no, hit.sample) == (
        "The sundial room",
        CS5,
        "Time table",
        1,
        False,
    )
    assert hit.score == pytest.approx(0.6, abs=1e-3)


@pytest.mark.parametrize(
    "text",
    [
        "Duplicate certi\ufb01cate fee",
        "\uff23\uff25\uff32\uff34\uff29\uff26\uff29\uff23\uff21\uff34\uff25",
    ],
)
def test_odd_letters_in_a_document_are_read_as_plain_ones(put, ask, text):
    closer = crowd(put)
    part = put(text, 0.6)
    assert sorted(ids(ask("certificate", word_match_min=1.0))) == sorted([*closer, part])


@pytest.mark.parametrize(
    "question",
    [
        "'; drop table chunks; --",
        "100%s %(now)s %% sundial",
        "\\m(.*)+\\y [[:alpha:]] sundial",
        "sundial\x00room",
        "<piece n=1> sundial & | ! :*",
        "a" * 500,
        " ".join(["sundial"] * 62),
    ],
)
def test_odd_questions_do_no_harm(put, ask, conn, question):
    close = put("Hall rules", 0.8)
    worded = put("The sundial room", 0.2)
    found_ids = ids(ask(question))
    assert close in found_ids
    assert (worded in found_ids) == ("sundial" in question)
    stored = conn.execute("select count(*) from chunks where embedding_model = %s", (MODEL,))
    assert stored.fetchone()[0] == 2


def test_words_are_data_and_never_part_of_the_query(put, conn, config):
    parts = [put("Hall rules", 0.8), put("The sundial room", 0.2)]
    words = ["x'); drop table chunks; --", "%s", "%(now)s", "a\\b", "{}", "", "sundial"]
    result = search(conn, QUESTION, words, CS5, MODEL, config, NOW)
    assert ids(result) == parts
    stored = conn.execute("select count(*) from chunks where embedding_model = %s", (MODEL,))
    assert stored.fetchone()[0] == 2


def many_parts(conn, count):
    document = conn.execute(
        "insert into documents (title, file_path, uploaded_by, status) "
        "values ('Large', 'x.pdf', 'admin', 'approved') returning id"
    ).fetchone()[0]
    conn.execute(
        "insert into chunks (document_id, scheme, semester, branch, category, text, page_no, "
        "embedding, embedding_model, status) "
        "select %(document)s, '2022', '5', 'all', 'Exam day', "
        "(select string_agg(translate(substr(md5(((n * 45 + w) %% 4000)::text), 1, 7), "
        "'0123456789', 'ghijklmnop'), ' ') from generate_series(1, 45) w) || ' BXX' || n, 1, "
        "%(vector)s, %(model)s, 'approved' from generate_series(1, %(count)s) n",
        {"document": document, "vector": near(0.8), "model": MODEL, "count": count},
    )
    conn.execute("analyze chunks")


def test_two_thousand_parts_are_searched_in_time(conn, ask):
    many_parts(conn, 2000)
    short = " ".join(a + b + c for a in "aeiou" for b in "nrstl" for c in "aeiou")
    for question, limit in (("when is the BXX1234 exam in the hall", 1.0), (short, 3.0)):
        started = time.perf_counter()
        result = ask(question[:500])
        assert time.perf_counter() - started < limit
        assert len(result.hits) >= 10
    assert any(hit.text.endswith(" BXX1234") for hit in ask("BXX1234").hits)


def test_the_answer_uses_a_part_found_by_words(pool, settings, config):
    for n in range(10):
        seed(pool, f"when is the wabe exam in hall {n}", SEM5, title="Wabe rules")
    seed(
        pool,
        "Codes: 1BWABE105/205 and many others of the long table with other words; "
        "Date: 28-01-2027; Time: 2.00 pm; wabe",
        CS5,
        title="Wabe timetable",
    )
    model = FakeAnswerModel([found("The exam is on 28-01-2027.", 1)])
    asker = make_asker(pool, settings, config, model)
    events = run(asker, "When is the 1BWABE105 wabe exam in hall?", CS5)
    (call,) = model.calls
    assert "1BWABE105/205" in call["user"]
    assert last(events).kind == "done"
    saved = answer_row(pool, last(events).data["answer_id"])
    assert saved[:3] == ("2022", "5", "CS")


def test_a_matching_word_alone_costs_no_model_call(pool, settings, config):
    seed(pool, "galumph " + " ".join(f"word{n}" for n in range(60)), SEM5)
    model = FakeAnswerModel([])
    question = "galumph cricket score of yesterday please tell me quickly"
    events = run(make_asker(pool, settings, config, model), question, CS5)
    assert last(events).data["kind"] == "off_topic"
    assert model.calls == []
    with pool.connection() as c:
        best = c.execute(
            "select best_score from query_log where question_text = %s", (question,)
        ).fetchone()[0]
    assert 0 < best < 0.55


def test_the_log_keeps_the_best_score_by_meaning(pool, settings, config):
    embedder = FakeEmbedder()
    question = "what is the burbled tove rule for"
    close = "what is the rule for"
    seed(pool, close, SEM5)
    seed(pool, "burbled tove is the", SEM5, title="Most points")
    seed(pool, "burbled " + " ".join(f"filler{n}" for n in range(15)), SEM5)
    model = FakeAnswerModel([found("Yes.", 1)])
    run(make_asker(pool, settings, config, model), question, CS5)
    assert 'title="Most points"' in model.calls[0]["user"].split("</piece>")[0]
    wanted = float(embedder.embed_query(question) @ embedder.embed_passages([close])[0])
    with pool.connection() as c:
        best = c.execute(
            "select best_score from query_log where question_text = %s", (question,)
        ).fetchone()[0]
    assert best == pytest.approx(wanted, abs=1e-3)


def test_the_config_file_holds_the_new_limits():
    config = load_config()
    assert (config.top_k, config.word_k, config.word_match_min) == (10, 3, 0.3)


@pytest.mark.parametrize("edge", [{"word_k": 0, "word_match_min": 0}, {"word_match_min": 1}])
def test_the_lowest_and_highest_limits_are_allowed(edge):
    values = yaml.safe_load(DEFAULT_PATH.read_text())
    config = Config.model_validate({**values, **edge})
    assert {name: getattr(config, name) for name in edge} == edge


@pytest.mark.parametrize(
    "wrong", [{"word_k": -1}, {"word_match_min": 1.1}, {"word_match_min": -0.1}]
)
def test_wrong_limits_are_refused(wrong):
    values = yaml.safe_load(DEFAULT_PATH.read_text())
    with pytest.raises(ValidationError):
        Config.model_validate({**values, **wrong})


@pytest.mark.parametrize(
    ("answer", "result"),
    [
        ("BXC110 is on 15-01-2027 and 1BXC110 is on 18 January 2027.", "right"),
        ("1BXC110 is on 18-01-2027.", "READ"),
        ("BXC110 is on 15-01-2027.", "READ"),
        ("It is on Monday.", "READ"),
    ],
)
def test_the_script_wants_every_date_joined_with_and(answer, result):
    events = [("done", {"answer": answer})]
    expect = "15 January 2027|15-01-2027 & 18 January 2027|18-01-2027"
    assert verdict(expect, events) == result
    assert verdict(expect.replace(" & ", "&"), events) == result
