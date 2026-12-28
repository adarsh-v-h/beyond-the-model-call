from pathlib import Path

import numpy as np
import psycopg
import pytest

from app.db import migrate

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"

TABLES = {
    "documents": {"id", "title", "file_path", "uploaded_by", "uploaded_at", "issued_on", "status"},
    "chunks": {
        "id",
        "document_id",
        "scheme",
        "semester",
        "branch",
        "category",
        "text",
        "page_no",
        "block_id",
        "embedding",
        "embedding_model",
        "valid_until",
        "status",
    },
    "blocks": {
        "id",
        "document_id",
        "page_no",
        "position",
        "kind",
        "title",
        "area",
        "text",
        "content",
        "image_key",
        "to_check",
    },
    "answers": {
        "id",
        "scheme",
        "semester",
        "branch",
        "category",
        "answer_text",
        "is_valid",
        "expires_at",
        "hit_count",
        "is_manual",
    },
    "question_variants": {
        "id",
        "answer_id",
        "scheme",
        "semester",
        "branch",
        "question_text",
        "cleaned_text",
        "embedding",
        "embedding_model",
        "status",
    },
    "answer_sources": {"answer_id", "chunk_id"},
    "answer_blocks": {"answer_id", "chunk_id"},
    "chunk_overrides": {"old_chunk_id", "new_chunk_id"},
    "unanswered": {
        "id",
        "question_text",
        "cleaned_text",
        "scheme",
        "semester",
        "branch",
        "asked_count",
        "category",
    },
    "answer_reports": {"answer_id", "session_id", "reported_at"},
    "query_log": {
        "id",
        "asked_at",
        "question_text",
        "scheme",
        "semester",
        "branch",
        "path",
        "model_calls",
        "best_score",
        "answer_id",
        "ms",
        "kind",
    },
    "events": {
        "id",
        "occurred_at",
        "event_name",
        "outcome",
        "actor_type",
        "target_type",
        "target_id",
        "data",
    },
    "categories": {"name"},
    "category_samples": {"category", "sample_question", "embedding"},
    "branches": {"code", "name", "spellings"},
}

CATEGORIES = {
    "Registration and fees",
    "Eligibility",
    "Timetable and hall ticket",
    "Exam day",
    "Absence and special cases",
    "Marks and grading",
    "Results",
    "Revaluation",
    "Backlogs and promotion",
    "Documents",
}


def columns(conn, table):
    rows = conn.execute(
        "select column_name from information_schema.columns "
        "where table_schema = 'public' and table_name = %s",
        (table,),
    ).fetchall()
    return {r[0] for r in rows}


def column_type(conn, table, column):
    return conn.execute(
        "select format_type(a.atttypid, a.atttypmod) from pg_attribute a "
        "where a.attrelid = %s::regclass and a.attname = %s",
        (table, column),
    ).fetchone()[0]


def new_document(conn):
    return conn.execute(
        "insert into documents (title, file_path, uploaded_by, issued_on, status) "
        "values ('Sample circular', 'data/uploads/x.pdf', 'admin', '2026-11-30', 'pending') "
        "returning id"
    ).fetchone()[0]


def new_chunk(conn, doc_id, status="pending", branch="all"):
    return conn.execute(
        "insert into chunks (document_id, scheme, semester, branch, category, text, page_no, "
        "embedding, embedding_model, status) values (%s, '2022', '5', %s, 'Exam day', "
        "'Phones are not allowed.', 1, %s, 'fake', %s) returning id",
        (doc_id, branch, np.ones(384, dtype=np.float32), status),
    ).fetchone()[0]


def new_answer(conn):
    return conn.execute(
        "insert into answers (scheme, semester, branch, category, answer_text) "
        "values ('2022', '5', 'CS', 'Exam day', 'No.') returning id"
    ).fetchone()[0]


def test_migrations_apply_every_file_in_order(pool_and_applied):
    _, applied = pool_and_applied
    files = sorted(p.name for p in MIGRATIONS.glob("*.sql"))
    assert files
    assert applied == files


def test_migrations_run_twice_change_nothing(pool):
    with pool.connection() as c:
        assert migrate(c) == []
        recorded = [r[0] for r in c.execute("select name from schema_migrations order by name")]
    assert recorded == sorted(p.name for p in MIGRATIONS.glob("*.sql"))


def test_every_designed_table_and_column_exists(conn):
    for table, wanted in TABLES.items():
        assert wanted <= columns(conn, table), table


@pytest.mark.parametrize(
    ("table", "column"),
    [
        ("chunks", "embedding"),
        ("question_variants", "embedding"),
        ("category_samples", "embedding"),
    ],
)
def test_vectors_have_384_numbers(conn, table, column):
    assert column_type(conn, table, column) == "vector(384)"


def test_pool_reads_vectors_as_arrays(conn):
    value = conn.execute("select '[1,2,3]'::vector").fetchone()[0]
    assert value.to_list() == [1.0, 2.0, 3.0]
    assert value.to_numpy().dtype == np.float32


@pytest.mark.parametrize("status", ["pending", "approved", "replaced", "withdrawn"])
def test_chunk_status_accepts_the_four_states(conn, status):
    new_chunk(conn, new_document(conn), status=status)


def test_chunk_status_refuses_anything_else(conn):
    doc = new_document(conn)
    with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
        new_chunk(conn, doc, status="live")


def test_document_status_refuses_an_unknown_state(conn):
    with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
        conn.execute(
            "insert into documents (title, file_path, uploaded_by, issued_on, status) "
            "values ('x', 'x.pdf', 'admin', '2026-11-30', 'draft')"
        )


def test_variant_status_is_original_or_reviewed(conn):
    answer = new_answer(conn)
    for i, status in enumerate(["original", "reviewed"]):
        conn.execute(
            "insert into question_variants (answer_id, scheme, semester, branch, question_text, "
            "cleaned_text, embedding, embedding_model, status) "
            "values (%s, '2022', '5', 'CS', 'q', %s, %s, 'fake', %s)",
            (answer, f"q {i}", np.ones(384, dtype=np.float32), status),
        )
    with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
        conn.execute(
            "insert into question_variants (answer_id, scheme, semester, branch, question_text, "
            "cleaned_text, embedding, embedding_model, status) "
            "values (%s, '2022', '5', 'CS', 'q', 'q 9', %s, 'fake', 'confirmed')",
            (answer, np.ones(384, dtype=np.float32)),
        )


def test_answer_defaults(conn):
    answer = new_answer(conn)
    row = conn.execute(
        "select hit_count, is_valid, is_manual from answers where id = %s", (answer,)
    ).fetchone()
    assert row == (0, True, False)


def test_same_cleaned_question_for_the_same_audience_is_stored_once(conn):
    answer = new_answer(conn)
    sql = (
        "insert into question_variants (answer_id, scheme, semester, branch, question_text, "
        "cleaned_text, embedding, embedding_model, status) "
        "values (%s, '2022', '5', %s, 'Late fee?', 'late fee', %s, 'fake', 'original')"
    )
    vec = np.ones(384, dtype=np.float32)
    conn.execute(sql, (answer, "CS", vec))
    conn.execute(sql, (answer, "EC", vec))
    with pytest.raises(psycopg.errors.UniqueViolation), conn.transaction():
        conn.execute(sql, (answer, "CS", vec))


def test_query_log_path_is_one_of_the_known_paths(conn):
    sql = (
        "insert into query_log (question_text, scheme, semester, branch, path, model_calls, ms) "
        "values ('q', '2022', '5', 'CS', %s, 0, 3)"
    )
    for path in ["exact", "new", "fallback", "clarify", "error"]:
        conn.execute(sql, (path,))
    with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
        conn.execute(sql, ("same",))


def test_deleting_an_answer_removes_its_links(conn):
    doc = new_document(conn)
    chunk = new_chunk(conn, doc)
    answer = new_answer(conn)
    conn.execute(
        "insert into answer_sources (answer_id, chunk_id) values (%s, %s)", (answer, chunk)
    )
    conn.execute("insert into answer_blocks (answer_id, chunk_id) values (%s, %s)", (answer, chunk))
    conn.execute("delete from answers where id = %s", (answer,))
    left = conn.execute(
        "select (select count(*) from answer_sources where answer_id = %s) "
        "+ (select count(*) from answer_blocks where answer_id = %s)",
        (answer, answer),
    ).fetchone()[0]
    assert left == 0


def test_six_branches_are_seeded_with_spellings(conn):
    rows = conn.execute("select code, name, spellings from branches").fetchall()
    assert {r[0] for r in rows} == {"CS", "IS", "EC", "EE", "ME", "CV"}
    by_code = {r[0]: r for r in rows}
    for code, name, spellings in rows:
        assert name.strip(), code
        assert spellings, code
        assert all(s == s.lower() for s in spellings), code
    assert {"cse", "computer science"} <= set(by_code["CS"][2])
    assert {"ece", "electronics and communication"} <= set(by_code["EC"][2])


def test_the_ten_categories_are_seeded(conn):
    names = {r[0] for r in conn.execute("select name from categories").fetchall()}
    assert names == CATEGORIES


def test_old_unanswered_rows_are_merged_by_their_cleaned_text(conn):
    conn.execute("delete from unanswered")
    conn.execute("alter table unanswered drop column cleaned_text")
    conn.execute("alter table unanswered add unique (question_text, scheme, semester, branch)")
    conn.execute(
        "insert into unanswered (question_text, scheme, semester, branch, asked_count) values "
        "('When is  the exam?', '2022', '5', 'CS', 2), ('when is the exam', '2022', '5', 'CS', 3), "
        "('when is the exam', '2022', '5', 'EC', 1)"
    )
    conn.execute((MIGRATIONS / "005_unanswered_cleaned.sql").read_text())
    rows = conn.execute(
        "select question_text, cleaned_text, branch, asked_count from unanswered order by branch"
    ).fetchall()
    assert rows == [
        ("When is  the exam?", "when is the exam", "CS", 5),
        ("when is the exam", "when is the exam", "EC", 1),
    ]
    with pytest.raises(psycopg.errors.UniqueViolation), conn.transaction():
        conn.execute(
            "insert into unanswered (question_text, cleaned_text, scheme, semester, branch) "
            "values ('When is the exam', 'when is the exam', '2022', '5', 'CS')"
        )


@pytest.mark.parametrize(("outcome", "actor"), [("maybe", "admin"), ("success", "robot")])
def test_events_refuse_unknown_outcomes_and_actors(conn, outcome, actor):
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(
            "insert into events (event_name, outcome, actor_type) values ('x', %s, %s)",
            (outcome, actor),
        )


def test_an_event_fills_its_time_and_empty_data(conn):
    when, now, data = conn.execute(
        "insert into events (event_name, outcome, actor_type) "
        "values ('x', 'success', 'system') returning occurred_at, now(), data"
    ).fetchone()
    assert (when, data) == (now, {})
