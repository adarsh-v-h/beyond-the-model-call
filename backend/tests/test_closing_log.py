import hashlib
import json
import logging
import re
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest

import app.event_log as event_log
from app.adapters.closing_judge import ClosingModel, StoredClosingJudge
from app.adapters.fakes import FakeAnswerModel, FakeClosingJudge, FakeEmbedder
from app.adapters.ports import EMBEDDING_DIM
from app.asking.ask import Asker
from app.asking.cache import AnswerCache
from app.asking.closing import ClosingDecision, ClosingRule, closing_log_data
from app.audience import Audience
from app.config import load_config
from app.parts import build_parts
from app.settings import Settings
from scripts.eval.closing_log import review_rows, to_tsv

ROOT = Path(__file__).resolve().parents[2]
WEIGHTS = ROOT / "backend" / "models" / "high-five" / "weights.npz"
CS5 = Audience("2022", "5", "CS")
CLOSING = {"kind": "closing", "message": "", "path": "clarify"}
AGREE = (0.93, 0.95, 0.9, 0.99, 0.85)
SPLIT = (0.9, 0.9, 0.2, 0.9, 0.9)
NETS = ("A", "B", "C", "D", "E")
HEADER = "event_id\tquestion_id\ttime\tdecision\trule\tA\tB\tC\tD\tE\tdisagree\ttext\twrong"


class NeverAsked:
    version = "never"

    def score(self, text: str) -> float:
        raise AssertionError("the judge must not be asked")

    def member_scores(self, text: str) -> tuple[float, ...]:
        raise AssertionError("the judge must not be asked")


class Broken:
    version = "broken"

    def score(self, text: str) -> float:
        return float("nan")

    def member_scores(self, text: str) -> tuple[float, ...]:
        return (float("nan"),) * 5


class Counting(FakeEmbedder):
    def __init__(self):
        self.calls = 0

    def embed_query(self, text):
        self.calls += 1
        return super().embed_query(text)


def sigmoid(value):
    return 1 / (1 + np.exp(-value))


def members(biases):
    count = len(biases)
    return ClosingModel(
        hidden_weights=np.zeros((count, EMBEDDING_DIM, 64)),
        hidden_bias=np.zeros((count, 64)),
        output_weights=np.zeros((count, 64)),
        output_bias=np.array(biases, dtype=float),
        embedding_model="fake-embedder",
        examples_digest="abc",
    )


@pytest.fixture
def config():
    return load_config().model_copy(update={"closing_min": 0.8})


def make_asker(pool, settings, config, judge):
    parts = replace(
        build_parts(settings, fake=True),
        answer_model=FakeAnswerModel([]),
        closing_judge=judge,
        embedder=FakeEmbedder(),
    )
    return Asker(pool, parts, config, AnswerCache(100))


def ask(asker, question, previous_reply=None):
    return [(event.kind, event.data) for event in asker.ask(question, CS5, previous_reply)]


def question_ids(pool, question):
    with pool.connection() as c:
        rows = c.execute(
            "select id from query_log where question_text = %s order by id", (question,)
        ).fetchall()
    return [row[0] for row in rows]


def closing_events(pool, question):
    with pool.connection() as c:
        return c.execute(
            "select outcome, actor_type, target_type, target_id, data, occurred_at from events "
            "where event_name = 'closing.decision' and data->>'original' = %s order by id",
            (question,),
        ).fetchall()


def test_member_scores_has_one_row_per_network_and_scores_is_their_lowest():
    rng = np.random.default_rng(7)
    model = ClosingModel(
        hidden_weights=rng.normal(scale=0.05, size=(5, EMBEDDING_DIM, 64)),
        hidden_bias=rng.normal(scale=0.05, size=(5, 64)),
        output_weights=rng.normal(scale=0.05, size=(5, 64)),
        output_bias=rng.normal(scale=0.5, size=5),
        embedding_model="fake-embedder",
        examples_digest="abc",
    )
    vectors = rng.normal(size=(3, EMBEDDING_DIM))
    each = model.member_scores(vectors)
    assert each.shape == (5, 3)
    assert ((each >= 0) & (each <= 1)).all()
    assert len({round(float(value), 6) for value in each[:, 0]}) > 1
    assert np.allclose(model.scores(vectors), each.min(axis=0))


def test_a_loaded_model_carries_the_digest_of_its_file(tmp_path):
    first, second = tmp_path / "first.npz", tmp_path / "second.npz"
    members([1.0, 2.0]).save(first)
    members([1.0, 2.5]).save(second)
    loaded = ClosingModel.load(first)
    assert loaded.version == hashlib.sha256(first.read_bytes()).hexdigest()[:12]
    assert ClosingModel.load(second).version != loaded.version
    assert ClosingModel.load(first).version == loaded.version


def test_a_model_built_in_memory_is_marked_unsaved():
    assert members([1.0]).version == "unsaved"


def test_the_stored_judge_gives_each_networks_score_from_one_embedding(tmp_path):
    embedder = Counting()
    path = tmp_path / "weights.npz"
    members([3.0, -1.0, 0.5, 2.0, 1.0]).save(path)
    model = ClosingModel.load(path)
    judge = StoredClosingJudge(embedder, model)
    scores = judge.member_scores("thanks")
    assert embedder.calls == 1
    assert isinstance(scores, tuple)
    assert [type(score) for score in scores] == [float] * 5
    assert scores == pytest.approx([sigmoid(b) for b in (3.0, -1.0, 0.5, 2.0, 1.0)])
    assert judge.score("thanks") == pytest.approx(sigmoid(-1.0))
    assert judge.version == hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def test_the_fake_judge_gives_five_scores():
    judge = FakeClosingJudge({"tulgey wood": 0.4, "uffish thanks": SPLIT})
    assert judge.member_scores("tulgey wood") == (0.4,) * 5
    assert judge.member_scores("uffish thanks") == SPLIT
    assert judge.score("uffish thanks") == 0.2
    assert judge.member_scores("anything else") == (0.0,) * 5
    assert judge.version == "fake"


@pytest.mark.parametrize(
    ("question", "previous_reply", "expected"),
    [
        ("ok thanks", "Which semester are you in?", ClosingDecision(False, "previous_reply_asks")),
        ("\U0001f44d", None, ClosingDecision(True, "emoji_only")),
        ("...", None, ClosingDecision(False, "no_letters")),
        ("a" * 501, None, ClosingDecision(False, "too_long")),
        ("a" * 501 + "?", None, ClosingDecision(False, "too_long")),
        ("\U0001f44d", "Which one?", ClosingDecision(False, "previous_reply_asks")),
        ("???", None, ClosingDecision(False, "no_letters")),
        ("." * 501, None, ClosingDecision(False, "no_letters")),
        ("\U0001f44d" * 501, None, ClosingDecision(False, "no_letters")),
        ("thanks?", None, ClosingDecision(False, "question_mark")),
    ],
)
def test_a_rule_that_decides_alone_is_named_and_asks_no_network(
    config, question, previous_reply, expected
):
    rule = ClosingRule(NeverAsked(), config)
    assert rule.decide(question, previous_reply) == expected
    assert rule.closes(question, previous_reply) is expected.closes


def test_the_networks_decide_the_rest_and_the_decision_keeps_their_scores(config):
    rule = ClosingRule(
        FakeClosingJudge({"mimsy thanks bye": AGREE, "uffish thanks": SPLIT}), config
    )
    assert rule.decide("  Mimsy  THANKS bye! ") == ClosingDecision(
        True, "model", "mimsy thanks bye", AGREE
    )
    assert rule.decide("uffish thanks") == ClosingDecision(False, "model", "uffish thanks", SPLIT)
    assert rule.decide("slithy toves") == ClosingDecision(
        False, "model", "slithy toves", (0.0,) * 5
    )
    assert rule.closes("  Mimsy  THANKS bye! ") is True
    assert rule.closes("uffish thanks") is False


def test_a_decision_cannot_be_changed():
    decision = ClosingDecision(True, "model", "mimsy thanks", AGREE)
    with pytest.raises(FrozenInstanceError):
        decision.closes = False


def test_a_score_exactly_at_the_cut_off_is_a_yes(config):
    rule = ClosingRule(FakeClosingJudge({"mome thanks": 0.8}), config)
    assert rule.decide("mome thanks").closes is True
    data = closing_log_data("mome thanks", rule.decide("mome thanks"), 0.8, "v")
    assert data["votes"] == dict.fromkeys(NETS, True)
    assert data["decision"] == "thumbs_up"


def test_the_log_data_of_a_thumbs_up_from_the_networks():
    decision = ClosingDecision(True, "model", "mimsy thanks bye", AGREE)
    data = closing_log_data("  Mimsy  THANKS bye! ", decision, 0.8, "abc123def456")
    assert data == {
        "original": "  Mimsy  THANKS bye! ",
        "cleaned": "mimsy thanks bye",
        "rule": "model",
        "scores": dict(zip(NETS, AGREE, strict=True)),
        "votes": dict.fromkeys(NETS, True),
        "cut_off": 0.8,
        "decision": "thumbs_up",
        "model_version": "abc123def456",
    }
    assert json.loads(json.dumps(data)) == data


def test_the_log_data_when_the_networks_disagree():
    decision = ClosingDecision(False, "model", "uffish thanks", SPLIT)
    data = closing_log_data("uffish thanks", decision, 0.8, "abc123def456")
    assert data["scores"] == dict(zip(NETS, SPLIT, strict=True))
    assert data["votes"] == {"A": True, "B": True, "C": False, "D": True, "E": True}
    assert data["decision"] == "reply"


def test_the_log_data_when_a_rule_decided_alone():
    asked = closing_log_data("thanks?", ClosingDecision(False, "question_mark"), 0.6, "v1")
    assert asked == {
        "original": "thanks?",
        "cleaned": None,
        "rule": "question_mark",
        "scores": None,
        "votes": None,
        "cut_off": 0.6,
        "decision": "reply",
        "model_version": "v1",
    }
    emoji = closing_log_data("\U0001f44d", ClosingDecision(True, "emoji_only"), 0.6, "v1")
    assert emoji["decision"] == "thumbs_up"
    assert emoji["scores"] is None


def test_a_thumbs_up_writes_one_row_linked_to_its_query_log_row(pool, settings, config):
    asker = make_asker(pool, settings, config, FakeClosingJudge({"mimsy thanks bye": AGREE}))
    question = "  Mimsy  THANKS bye! "
    assert ask(asker, question) == [("fallback", CLOSING)]
    ids = question_ids(pool, question)
    rows = closing_events(pool, question)
    assert len(ids) == 1
    assert len(rows) == 1
    outcome, actor, target_type, target_id, data, occurred_at = rows[0]
    assert (outcome, actor, target_type, target_id) == ("success", "system", "question", ids[0])
    assert data == closing_log_data(
        question, ClosingDecision(True, "model", "mimsy thanks bye", AGREE), 0.8, "fake"
    )
    assert occurred_at is not None


def test_a_message_the_networks_send_to_a_reply_is_logged_too(pool, settings, config):
    asker = make_asker(pool, settings, config, FakeClosingJudge({"uffish thanks": SPLIT}))
    events = ask(asker, "uffish thanks")
    assert events != [("fallback", CLOSING)]
    rows = closing_events(pool, "uffish thanks")
    assert len(rows) == 1
    assert rows[0][3] == question_ids(pool, "uffish thanks")[0]
    data = rows[0][4]
    assert data["decision"] == "reply"
    assert data["rule"] == "model"
    assert data["cleaned"] == "uffish thanks"
    assert data["scores"] == dict(zip(NETS, SPLIT, strict=True))
    assert data["votes"] == {"A": True, "B": True, "C": False, "D": True, "E": True}
    assert data["cut_off"] == 0.8
    assert data["model_version"] == "fake"


def test_a_message_decided_by_a_rule_is_logged_without_scores(pool, settings, config):
    asker = make_asker(pool, settings, config, NeverAsked())
    question = "mimsy borogove wabe gimble?"
    ask(asker, question)
    rows = closing_events(pool, question)
    assert len(rows) == 1
    assert rows[0][3] == question_ids(pool, question)[0]
    assert rows[0][4] == {
        "original": question,
        "cleaned": None,
        "rule": "question_mark",
        "scores": None,
        "votes": None,
        "cut_off": 0.8,
        "decision": "reply",
        "model_version": "never",
    }


def test_a_closing_after_a_reply_that_asks_is_logged_with_that_rule(pool, settings, config):
    asker = make_asker(pool, settings, config, NeverAsked())
    ask(asker, "frabjous thanks", "Which semester are you in?")
    rows = closing_events(pool, "frabjous thanks")
    assert [row[4]["rule"] for row in rows] == ["previous_reply_asks"]
    assert rows[0][4]["decision"] == "reply"


def test_every_ask_writes_its_own_row(pool, settings, config):
    asker = make_asker(pool, settings, config, FakeClosingJudge({"callooh thanks": AGREE}))
    ask(asker, "callooh thanks")
    ask(asker, "callooh thanks")
    ids = question_ids(pool, "callooh thanks")
    assert len(ids) == 2
    assert [row[3] for row in closing_events(pool, "callooh thanks")] == ids


def test_a_log_that_fails_in_python_leaves_the_reply_and_the_query_log(
    pool, settings, config, monkeypatch, caplog
):
    real_write = event_log.write

    def failing(conn, event_name, *args, **kwargs):
        if event_name == "closing.decision":
            raise RuntimeError("the log is down")
        return real_write(conn, event_name, *args, **kwargs)

    monkeypatch.setattr(event_log, "write", failing)
    asker = make_asker(pool, settings, config, FakeClosingJudge({"vorpal thanks": AGREE}))
    with caplog.at_level(logging.WARNING):
        assert ask(asker, "vorpal thanks") == [("fallback", CLOSING)]
    assert len(question_ids(pool, "vorpal thanks")) == 1
    assert closing_events(pool, "vorpal thanks") == []
    assert any(record.levelno >= logging.WARNING for record in caplog.records)


def test_a_log_that_fails_in_the_database_leaves_the_reply_and_the_query_log(
    pool, settings, config, caplog
):
    asker = make_asker(pool, settings, config, Broken())
    with caplog.at_level(logging.WARNING):
        events = ask(asker, "manxome thanks")
    assert events
    assert events != [("fallback", CLOSING)]
    assert len(question_ids(pool, "manxome thanks")) == 1
    assert closing_events(pool, "manxome thanks") == []
    assert any(record.levelno >= logging.WARNING for record in caplog.records)
    working = make_asker(pool, settings, config, FakeClosingJudge({"beamish thanks": AGREE}))
    assert ask(working, "beamish thanks") == [("fallback", CLOSING)]
    assert len(closing_events(pool, "beamish thanks")) == 1


def test_the_review_list_holds_thumbs_ups_and_disagreements_only(pool, settings, config):
    judge = FakeClosingJudge({"galumphing thanks": AGREE, "galumphing ok bye": SPLIT})
    asker = make_asker(pool, settings, config, judge)
    for question in (
        "galumphing thanks",
        "galumphing ok bye",
        "galumphing wabe gyre",
        "galumphing wabe gimble gyre?",
    ):
        ask(asker, question)
    with pool.connection() as conn:
        rows = [row for row in review_rows(conn) if "galumphing" in row["original"]]
    assert [row["original"] for row in rows] == ["galumphing thanks", "galumphing ok bye"]
    assert [row["event_id"] for row in rows] == sorted(row["event_id"] for row in rows)
    first, second = rows
    assert set(first) == {
        "event_id",
        "question_id",
        "occurred_at",
        "decision",
        "rule",
        "scores",
        "votes",
        "original",
    }
    assert first["question_id"] == question_ids(pool, "galumphing thanks")[0]
    assert isinstance(first["occurred_at"], datetime)
    assert (first["decision"], first["rule"]) == ("thumbs_up", "model")
    assert first["scores"] == dict(zip(NETS, AGREE, strict=True))
    assert (second["decision"], second["rule"]) == ("reply", "model")
    assert second["scores"] == dict(zip(NETS, SPLIT, strict=True))
    assert first["votes"] == dict.fromkeys(NETS, True)
    assert second["votes"] == {"A": True, "B": True, "C": False, "D": True, "E": True}


def test_a_thumbs_up_from_the_emoji_rule_is_on_the_review_list(pool, settings, config):
    asker = make_asker(pool, settings, config, NeverAsked())
    assert ask(asker, "\U0001f44c") == [("fallback", CLOSING)]
    with pool.connection() as conn:
        rows = [row for row in review_rows(conn) if row["original"] == "\U0001f44c"]
    assert [(row["decision"], row["rule"], row["scores"], row["votes"]) for row in rows] == [
        ("thumbs_up", "emoji_only", None, None)
    ]


def test_the_review_list_as_tab_separated_text():
    at = datetime(2026, 12, 25, 17, 30, 5, 123456, tzinfo=UTC)
    rows = [
        {
            "event_id": 41,
            "question_id": 7,
            "occurred_at": at,
            "decision": "reply",
            "rule": "model",
            "scores": dict(zip(NETS, SPLIT, strict=True)),
            "votes": {"A": True, "B": True, "C": False, "D": True, "E": True},
            "original": "  uffish\tthanks\n  now ",
        },
        {
            "event_id": 42,
            "question_id": 8,
            "occurred_at": at,
            "decision": "thumbs_up",
            "rule": "model",
            "scores": dict(zip(NETS, AGREE, strict=True)),
            "votes": dict.fromkeys(NETS, True),
            "original": "mimsy thanks",
        },
        {
            "event_id": 43,
            "question_id": 9,
            "occurred_at": at,
            "decision": "thumbs_up",
            "rule": "emoji_only",
            "scores": None,
            "votes": None,
            "original": "\U0001f44d",
        },
    ]
    time = "2026-12-25T17:30:05+00:00"
    assert to_tsv(rows) == "\n".join(
        [
            HEADER,
            f"41\t7\t{time}\treply\tmodel\t0.90\t0.90\t0.20\t0.90\t0.90\tyes\tuffish thanks now\t",
            f"42\t8\t{time}\tthumbs_up\tmodel\t0.93\t0.95\t0.90\t0.99\t0.85\tno\tmimsy thanks\t",
            f"43\t9\t{time}\tthumbs_up\temoji_only\t\t\t\t\t\tno\t\U0001f44d\t",
        ]
    )
    assert to_tsv([]) == HEADER


@pytest.fixture(scope="module")
def real_judge():
    return build_parts(Settings(), fake=False).closing_judge


@pytest.mark.model
def test_the_model_in_the_repo_gives_five_scores_and_its_version(real_judge):
    scores = real_judge.member_scores("ok thanks")
    assert len(scores) == 5
    assert all(0.6 <= score <= 1.0 for score in scores)
    assert real_judge.score("ok thanks") == pytest.approx(min(scores))
    assert re.fullmatch(r"[0-9a-f]{12}", real_judge.version)
    assert real_judge.version == hashlib.sha256(WEIGHTS.read_bytes()).hexdigest()[:12]


@pytest.mark.model
def test_the_real_rule_keeps_the_five_scores_of_a_closing(real_judge):
    decision = ClosingRule(real_judge, load_config()).decide("ok thanks")
    assert (decision.closes, decision.rule, decision.cleaned) == (True, "model", "ok thanks")
    assert decision.scores == pytest.approx(real_judge.member_scores("ok thanks"))
