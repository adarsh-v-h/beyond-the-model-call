import numpy as np
import pytest

from app.adapters.fakes import FakeEmbedder
from app.audience import Audience
from app.config import load_config
from app.documents.approve import Action, ApproveResult, approve, withdraw
from app.documents.errors import DocumentError, Problem

EMB = FakeEmbedder()
SEM5 = Audience("2022", "5", "all")
CS5 = Audience("2022", "5", "CS")
EC5 = Audience("2022", "5", "EC")


@pytest.fixture
def config():
    return load_config()


def make_doc(conn, status="pending", title="Notice"):
    return conn.execute(
        "insert into documents (title, file_path, uploaded_by, issued_on, status) "
        "values (%s, 'x.pdf', 'admin', '2026-12-01', %s) returning id",
        (title, status),
    ).fetchone()[0]


def make_chunk(conn, doc, text, aud, status="pending", category="Exam day"):
    return conn.execute(
        "insert into chunks (document_id, scheme, semester, branch, category, text, page_no, "
        "embedding, embedding_model, status) values (%s, %s, %s, %s, %s, %s, 1, %s, %s, %s) "
        "returning id",
        (
            doc,
            aud.scheme,
            aud.semester,
            aud.branch,
            category,
            text,
            EMB.embed_passages([text])[0],
            EMB.model_name,
            status,
        ),
    ).fetchone()[0]


def make_answer(conn, aud, question, sources=()):
    answer = conn.execute(
        "insert into answers (scheme, semester, branch, category, answer_text) "
        "values (%s, %s, %s, 'Exam day', 'Some answer.') returning id",
        (aud.scheme, aud.semester, aud.branch),
    ).fetchone()[0]
    conn.execute(
        "insert into question_variants (answer_id, scheme, semester, branch, question_text, "
        "cleaned_text, embedding, embedding_model) values (%s, %s, %s, %s, %s, %s, %s, %s)",
        (
            answer,
            aud.scheme,
            aud.semester,
            aud.branch,
            question,
            question,
            EMB.embed_query(question),
            EMB.model_name,
        ),
    )
    for chunk in sources:
        conn.execute(
            "insert into answer_sources (answer_id, chunk_id) values (%s, %s)", (answer, chunk)
        )
    return answer


def status_of(conn, table, row_id):
    return conn.execute(f"select status from {table} where id = %s", (row_id,)).fetchone()[0]


def is_valid(conn, answer):
    return conn.execute("select is_valid from answers where id = %s", (answer,)).fetchone()[0]


def blocks(conn):
    return set(conn.execute("select answer_id, chunk_id from answer_blocks").fetchall())


def overrides(conn):
    return set(conn.execute("select old_chunk_id, new_chunk_id from chunk_overrides").fetchall())


def test_add_and_skip(conn, config):
    doc = make_doc(conn)
    kept = make_chunk(conn, doc, "Carry the hall ticket every day.", SEM5)
    dropped = make_chunk(conn, doc, "Page footer text.", SEM5)
    result = approve(conn, EMB, config, doc, [Action(kept, "add"), Action(dropped, "skip")])
    assert result == ApproveResult(invalidated=frozenset(), blocked=frozenset())
    assert status_of(conn, "chunks", kept) == "approved"
    assert status_of(conn, "chunks", dropped) == "withdrawn"
    assert status_of(conn, "documents", doc) == "approved"


def test_replace_with_the_same_audience_retires_the_old_piece(conn, config):
    old_doc = make_doc(conn, "approved")
    old = make_chunk(conn, old_doc, "Submit the project by 5 January.", SEM5, "approved")
    answer = make_answer(conn, SEM5, "project deadline", sources=[old])
    doc = make_doc(conn)
    new = make_chunk(conn, doc, "Submit the project by 10 January.", SEM5)
    result = approve(conn, EMB, config, doc, [Action(new, "replace", old)])
    assert status_of(conn, "chunks", old) == "replaced"
    assert status_of(conn, "chunks", new) == "approved"
    assert is_valid(conn, answer) is False
    assert answer in result.invalidated
    assert overrides(conn) == set()


def test_replace_with_a_narrower_audience_hides_the_old_piece_only_from_it(conn, config):
    old_doc = make_doc(conn, "approved")
    old = make_chunk(conn, old_doc, "Submit the project by 5 January.", SEM5, "approved")
    answer = make_answer(conn, SEM5, "project deadline", sources=[old])
    doc = make_doc(conn)
    new = make_chunk(conn, doc, "CS students submit the project by 10 January.", CS5)
    result = approve(conn, EMB, config, doc, [Action(new, "replace", old)])
    assert status_of(conn, "chunks", old) == "approved"
    assert overrides(conn) == {(old, new)}
    assert (answer, new) in blocks(conn)
    assert answer in result.blocked
    assert is_valid(conn, answer) is True


def test_update_merges_the_text_and_embeds_it_again(conn, config):
    old_doc = make_doc(conn, "approved")
    old = make_chunk(conn, old_doc, "Old notice\n\nPhones are not allowed.", SEM5, "approved")
    doc = make_doc(conn)
    new = make_chunk(conn, doc, "New notice\n\nSmart watches are not allowed.", SEM5)
    approve(conn, EMB, config, doc, [Action(new, "update", old)])
    text, vector = conn.execute(
        "select text, embedding from chunks where id = %s", (new,)
    ).fetchone()
    assert text == "Old notice\n\nPhones are not allowed.\n\nSmart watches are not allowed."
    assert np.allclose(vector.to_numpy(), EMB.embed_passages([text])[0])
    assert status_of(conn, "chunks", old) == "replaced"


def test_update_of_a_piece_without_a_blank_line_adds_its_whole_text(conn, config):
    old = make_chunk(conn, make_doc(conn, "approved"), "Old\n\nRule A.", SEM5, "approved")
    doc = make_doc(conn)
    new = make_chunk(conn, doc, "Rule B.", SEM5)
    approve(conn, EMB, config, doc, [Action(new, "update", old)])
    text = conn.execute("select text from chunks where id = %s", (new,)).fetchone()[0]
    assert text == "Old\n\nRule A.\n\nRule B."


def test_a_new_narrower_piece_blocks_similar_wider_answers(conn, config):
    shared = make_answer(conn, SEM5, "project submission date")
    other = make_answer(conn, SEM5, "canteen timings")
    doc = make_doc(conn)
    piece = make_chunk(conn, doc, "project submission date", CS5)
    result = approve(conn, EMB, config, doc, [Action(piece, "add")])
    assert (shared, piece) in blocks(conn)
    assert (other, piece) not in blocks(conn)
    assert result.blocked == frozenset({shared})
    assert is_valid(conn, shared) is True


def test_a_new_piece_for_the_same_audience_invalidates_similar_answers(conn, config):
    same = make_answer(conn, CS5, "project submission date")
    ec_answer = make_answer(conn, EC5, "project submission date")
    doc = make_doc(conn)
    piece = make_chunk(conn, doc, "project submission date", CS5)
    result = approve(conn, EMB, config, doc, [Action(piece, "add")])
    assert is_valid(conn, same) is False
    assert result.invalidated == frozenset({same})
    assert is_valid(conn, ec_answer) is True
    assert not any(a == ec_answer for a, _ in blocks(conn))


def test_a_wider_piece_leaves_narrower_answers_alone(conn, config):
    narrow = make_answer(conn, CS5, "project submission date")
    doc = make_doc(conn)
    piece = make_chunk(conn, doc, "project submission date", SEM5)
    result = approve(conn, EMB, config, doc, [Action(piece, "add")])
    assert result == ApproveResult(invalidated=frozenset(), blocked=frozenset())
    assert is_valid(conn, narrow) is True


def refused(conn, config, doc, actions, problem, detail):
    with pytest.raises(DocumentError) as error:
        approve(conn, EMB, config, doc, actions)
    assert (error.value.problem, error.value.detail) == (problem, detail)


def test_every_pending_piece_needs_one_action(conn, config):
    doc = make_doc(conn)
    a = make_chunk(conn, doc, "One.", SEM5)
    b = make_chunk(conn, doc, "Two.", SEM5)
    refused(
        conn,
        config,
        doc,
        [Action(a, "add")],
        Problem.INVALID,
        "every pending piece needs one action",
    )
    refused(
        conn,
        config,
        doc,
        [Action(a, "add"), Action(a, "skip"), Action(b, "add")],
        Problem.INVALID,
        "every pending piece needs one action",
    )
    other = make_chunk(conn, make_doc(conn), "Three.", SEM5)
    refused(
        conn,
        config,
        doc,
        [Action(a, "add"), Action(b, "add"), Action(other, "add")],
        Problem.INVALID,
        "every pending piece needs one action",
    )
    assert status_of(conn, "chunks", a) == "pending"
    assert status_of(conn, "documents", doc) == "pending"


@pytest.mark.parametrize("column", ["scheme", "semester", "branch", "category"])
def test_missing_labels_are_refused_unless_skipped(conn, config, column):
    doc = make_doc(conn)
    piece = make_chunk(conn, doc, "Report at 9 am.", CS5)
    conn.execute(f"update chunks set {column} = null where id = %s", (piece,))
    refused(
        conn,
        config,
        doc,
        [Action(piece, "add")],
        Problem.INVALID,
        f"piece {piece} has missing labels",
    )
    approve(conn, EMB, config, doc, [Action(piece, "skip")])
    assert status_of(conn, "chunks", piece) == "withdrawn"


def test_replace_needs_an_approved_target_of_another_document(conn, config):
    doc = make_doc(conn)
    piece = make_chunk(conn, doc, "Rule.", SEM5)
    sibling = make_chunk(conn, doc, "Other rule.", SEM5)
    approved_sibling = make_chunk(conn, doc, "Approved sibling.", SEM5, "approved")
    pending_target = make_chunk(conn, make_doc(conn), "Old rule.", SEM5)
    for kind in ("replace", "update"):
        for target in (None, pending_target, sibling, approved_sibling, 999999):
            refused(
                conn,
                config,
                doc,
                [Action(piece, kind, target), Action(sibling, "skip")],
                Problem.INVALID,
                f"piece {piece} needs an approved target",
            )


def test_add_or_skip_with_a_target_is_refused(conn, config):
    target = make_chunk(conn, make_doc(conn, "approved"), "Old.", SEM5, "approved")
    doc = make_doc(conn)
    piece = make_chunk(conn, doc, "New.", SEM5)
    for kind in ("add", "skip"):
        refused(
            conn,
            config,
            doc,
            [Action(piece, kind, target)],
            Problem.INVALID,
            f"piece {piece} must not have a target",
        )


def test_a_piece_wider_than_its_target_is_refused(conn, config):
    target = make_chunk(conn, make_doc(conn, "approved"), "CS rule.", CS5, "approved")
    doc = make_doc(conn)
    piece = make_chunk(conn, doc, "Rule for all.", SEM5)
    refused(
        conn,
        config,
        doc,
        [Action(piece, "replace", target)],
        Problem.INVALID,
        f"piece {piece} is wider than its target",
    )
    ec_target = make_chunk(conn, make_doc(conn, "approved"), "EC rule.", EC5, "approved")
    cs_doc = make_doc(conn)
    cs_piece = make_chunk(conn, cs_doc, "CS rule.", CS5)
    refused(
        conn,
        config,
        cs_doc,
        [Action(cs_piece, "replace", ec_target)],
        Problem.INVALID,
        f"piece {cs_piece} is wider than its target",
    )


def test_only_pending_documents_and_known_ones(conn, config):
    done = make_doc(conn, "approved")
    refused(conn, config, done, [], Problem.CONFLICT, "document is not pending")
    refused(conn, config, 999999, [], Problem.NOT_FOUND, "document not found")


def test_withdraw_reopens_the_wider_piece_and_invalidates_answers(conn, config):
    old = make_chunk(conn, make_doc(conn, "approved"), "Submit by 5 January.", SEM5, "approved")
    doc = make_doc(conn)
    new = make_chunk(conn, doc, "CS submit by 10 January.", CS5)
    approve(conn, EMB, config, doc, [Action(new, "replace", old)])
    cs_answer = make_answer(conn, CS5, "cs project deadline", sources=[new])
    result = withdraw(conn, doc)
    assert result == ApproveResult(invalidated=frozenset({cs_answer}), blocked=frozenset())
    assert status_of(conn, "documents", doc) == "withdrawn"
    assert status_of(conn, "chunks", new) == "withdrawn"
    assert status_of(conn, "chunks", old) == "approved"
    assert overrides(conn) == set()
    assert is_valid(conn, cs_answer) is False


def test_withdraw_only_an_approved_document(conn):
    with pytest.raises(DocumentError) as error:
        withdraw(conn, make_doc(conn, "pending"))
    assert (error.value.problem, error.value.detail) == (
        Problem.CONFLICT,
        "document is not approved",
    )
    with pytest.raises(DocumentError) as error:
        withdraw(conn, 999999)
    assert error.value.problem == Problem.NOT_FOUND


def replaced_chain(conn, config, *texts, audience=SEM5):
    docs, pieces = [], []
    for text in texts:
        doc = make_doc(conn)
        piece = make_chunk(conn, doc, text, audience)
        action = Action(piece, "replace", pieces[-1]) if pieces else Action(piece, "add")
        approve(conn, EMB, config, doc, [action])
        docs.append(doc)
        pieces.append(piece)
    return docs, pieces


def statuses(conn, pieces):
    return [status_of(conn, "chunks", piece) for piece in pieces]


@pytest.mark.parametrize("kind", ["replace", "update"])
def test_withdraw_brings_back_the_piece_it_replaced(conn, config, kind):
    old = make_chunk(conn, make_doc(conn, "approved"), "Submit by 5 January.", SEM5, "approved")
    doc = make_doc(conn)
    new = make_chunk(conn, doc, "Submit by 10 January.", SEM5)
    approve(conn, EMB, config, doc, [Action(new, kind, old)])
    assert statuses(conn, [old, new]) == ["replaced", "approved"]
    withdraw(conn, doc)
    assert statuses(conn, [old, new]) == ["approved", "withdrawn"]


def test_withdraw_brings_back_only_the_last_version(conn, config):
    docs, pieces = replaced_chain(conn, config, "Fee Rs 100.", "Fee Rs 200.", "Fee Rs 300.")
    withdraw(conn, docs[2])
    assert statuses(conn, pieces) == ["replaced", "approved", "withdrawn"]
    withdraw(conn, docs[1])
    assert statuses(conn, pieces) == ["approved", "withdrawn", "withdrawn"]


def test_a_withdrawn_middle_version_never_comes_back(conn, config):
    docs, pieces = replaced_chain(conn, config, "Fee Rs 100.", "Fee Rs 200.", "Fee Rs 300.")
    withdraw(conn, docs[1])
    assert statuses(conn, pieces) == ["replaced", "withdrawn", "approved"]
    withdraw(conn, docs[2])
    assert statuses(conn, pieces) == ["approved", "withdrawn", "withdrawn"]


def test_a_withdrawn_first_version_never_comes_back(conn, config):
    docs, pieces = replaced_chain(conn, config, "Fee Rs 100.", "Fee Rs 200.")
    withdraw(conn, docs[0])
    assert statuses(conn, pieces) == ["withdrawn", "approved"]
    withdraw(conn, docs[1])
    assert statuses(conn, pieces) == ["withdrawn", "withdrawn"]


def test_a_new_version_of_a_narrower_piece_still_hides_the_wider_one(conn, config):
    wide = make_chunk(conn, make_doc(conn, "approved"), "Submit by 5 January.", SEM5, "approved")
    answer = make_answer(conn, SEM5, "project deadline", sources=[wide])
    first_doc = make_doc(conn)
    first = make_chunk(conn, first_doc, "CS submit by 10 January.", CS5)
    approve(conn, EMB, config, first_doc, [Action(first, "replace", wide)])
    second_doc = make_doc(conn)
    second = make_chunk(conn, second_doc, "CS submit by 15 January.", CS5)
    result = approve(conn, EMB, config, second_doc, [Action(second, "replace", first)])
    assert (wide, second) in overrides(conn)
    assert (answer, second) in blocks(conn)
    assert answer in result.blocked
    withdraw(conn, second_doc)
    assert statuses(conn, [wide, first, second]) == ["approved", "approved", "withdrawn"]
    assert overrides(conn) == {(wide, first)}


def test_withdraw_names_the_answers_its_pieces_were_blocking(conn, config):
    wide = make_chunk(conn, make_doc(conn, "approved"), "Submit by 5 January.", SEM5, "approved")
    answer = make_answer(conn, SEM5, "project deadline", sources=[wide])
    first_doc = make_doc(conn)
    first = make_chunk(conn, first_doc, "CS submit by 10 January.", CS5)
    approve(conn, EMB, config, first_doc, [Action(first, "replace", wide)])
    second_doc = make_doc(conn)
    second = make_chunk(conn, second_doc, "CS submit by 15 January.", CS5)
    approve(conn, EMB, config, second_doc, [Action(second, "replace", first)])
    assert withdraw(conn, second_doc) == ApproveResult(frozenset(), frozenset({answer}))
    assert withdraw(conn, first_doc) == ApproveResult(frozenset(), frozenset({answer}))


def test_a_piece_that_came_back_can_be_replaced_again(conn, config):
    old = make_chunk(conn, make_doc(conn, "approved"), "Submit by 5 January.", SEM5, "approved")
    doc = make_doc(conn)
    new = make_chunk(conn, doc, "Submit by 10 January.", SEM5)
    approve(conn, EMB, config, doc, [Action(new, "replace", old)])
    withdraw(conn, doc)
    link = conn.execute("select replaced_by from chunks where id = %s", (old,)).fetchone()
    assert link == (None,)
    again_doc = make_doc(conn)
    again = make_chunk(conn, again_doc, "Submit by 12 January.", SEM5)
    approve(conn, EMB, config, again_doc, [Action(again, "replace", old)])
    assert statuses(conn, [old, new, again]) == ["replaced", "withdrawn", "approved"]
    withdraw(conn, again_doc)
    assert statuses(conn, [old, new, again]) == ["approved", "withdrawn", "withdrawn"]
