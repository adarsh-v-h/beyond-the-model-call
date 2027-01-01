import json
import re
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from app.adapters.closing_judge import ClosingModel, StoredClosingJudge
from app.adapters.fakes import FakeAnswerModel, FakeClosingJudge, FakeEmbedder
from app.adapters.ports import EMBEDDING_DIM
from app.asking.ask import Asker
from app.asking.cache import AnswerCache
from app.asking.clean import clean
from app.asking.closing import ClosingRule
from app.audience import Audience
from app.config import Config, load_config
from app.parts import build_parts
from app.settings import Settings
from scripts.train.closing import (
    chat_training_rows,
    digest,
    document_words,
    load_chat_rows,
    load_examples,
    train,
    training_rows,
)

ROOT = Path(__file__).resolve().parents[2]
HIGH_FIVE = ROOT / "backend" / "models" / "high-five"
CS5 = Audience("2022", "5", "CS")
CLOSING = {"kind": "closing", "message": "", "path": "clarify"}
EXAMPLES = [
    ("thanks", True),
    ("ok thanks", True),
    ("bye", True),
    ("thanks a lot", True),
    ("got it", True),
    ("ok bye", True),
    ("when is the exam", False),
    ("what is the late fee", False),
    ("hall ticket not received", False),
    ("result date", False),
    ("thanks and what is the fee", False),
    ("hi", False),
]
WORDS = [
    "timetable",
    "revaluation",
    "attendance",
    "backlog",
    "syllabus",
    "supplementary",
    "registration",
    "photocopy",
    "eligibility",
    "practical",
    "internal",
    "condonation",
]
CLOSINGS = [text for text, closing in EXAMPLES if closing]


class Always:
    version = "always"

    def score(self, text: str) -> float:
        return 1.0

    def member_scores(self, text: str) -> tuple[float, ...]:
        return (1.0,) * 5


class NeverAsked:
    version = "never"

    def score(self, text: str) -> float:
        raise AssertionError("the judge must not be asked")

    def member_scores(self, text: str) -> tuple[float, ...]:
        raise AssertionError("the judge must not be asked")


class NoSearch(FakeEmbedder):
    def embed_query(self, text):
        raise AssertionError("a closing must not be embedded for search")


class Counting(FakeEmbedder):
    def __init__(self):
        self.calls = 0

    def embed_query(self, text):
        self.calls += 1
        return super().embed_query(text)


@pytest.fixture
def config():
    return load_config().model_copy(update={"closing_min": 0.8})


def make_asker(pool, settings, config, judge, embedder=None):
    parts = replace(
        build_parts(settings, fake=True),
        answer_model=FakeAnswerModel([]),
        closing_judge=judge,
        embedder=embedder or FakeEmbedder(),
    )
    return Asker(pool, parts, config, AnswerCache(100))


def ask(asker, question):
    return [(event.kind, event.data) for event in asker.ask(question, CS5)]


def kind_of(asker, question):
    events = ask(asker, question)
    assert [kind for kind, _ in events] == ["fallback"]
    return events[0][1]["kind"]


def logged(pool, question):
    with pool.connection() as c:
        return c.execute(
            "select path, kind, model_calls from query_log where question_text = %s order by id",
            (question,),
        ).fetchall()


def wanted(pool, cleaned):
    with pool.connection() as c:
        return c.execute(
            "select count(*) from unanswered where cleaned_text = %s", (cleaned,)
        ).fetchone()[0]


def test_a_closing_message_gets_a_reaction_and_nothing_else(pool, settings, config):
    asker = make_asker(
        pool, settings, config, FakeClosingJudge({"brillig thanks bye": 0.93}), NoSearch()
    )
    question = "  Brillig  THANKS bye! "
    assert ask(asker, question) == [("fallback", CLOSING)]
    assert logged(pool, question) == [("clarify", "closing", 0)]
    assert wanted(pool, "brillig thanks bye") == 0


def test_the_cut_off_comes_from_the_config(pool, settings, config):
    scores = {"mome bye": 0.79, "mimsy bye": 0.8}
    asker = make_asker(pool, settings, config, FakeClosingJudge(scores))
    assert kind_of(asker, "mome bye") != "closing"
    assert kind_of(asker, "mimsy bye") == "closing"
    lower = config.model_copy(update={"closing_min": 0.5})
    assert kind_of(make_asker(pool, settings, lower, FakeClosingJudge(scores)), "mome bye") == (
        "closing"
    )


def test_a_question_mark_anywhere_stops_the_reaction(pool, settings, config):
    asker = make_asker(pool, settings, config, Always())
    assert kind_of(asker, "outgrabe thanks?") != "closing"
    assert kind_of(asker, "thanks? outgrabe") != "closing"
    assert kind_of(asker, "outgrabe thanks") == "closing"


def test_empty_and_too_long_messages_keep_their_own_reply(pool, settings, config):
    asker = make_asker(pool, settings, config, Always())
    assert kind_of(asker, "!!!") == "empty"
    assert kind_of(asker, "thanks " * 80) == "too_long"


def test_a_closing_wins_over_the_greeting_and_the_short_question_reply(pool, settings, config):
    asker = make_asker(pool, settings, config, Always())
    assert kind_of(asker, "thanks") == "closing"
    assert kind_of(asker, "ok bye") == "closing"
    assert kind_of(asker, "thanks for the 3rd sem info") == "closing"


def test_the_fake_parts_never_call_a_message_a_closing(pool, settings, config):
    parts = build_parts(settings, fake=True)
    assert parts.closing_judge.score("thanks") == 0.0
    asker = Asker(pool, parts, config, AnswerCache(100))
    assert kind_of(asker, "thanks") == "greeting"


def test_the_fake_judge_gives_the_score_it_was_given():
    judge = FakeClosingJudge({"tulgey wood": 0.4})
    assert judge.score("tulgey wood") == 0.4
    assert judge.score("anything else") == 0.0


def test_the_cut_off_in_the_config_file():
    assert load_config().closing_min == 0.6


def made_up(rows):
    return [row for row in rows if row not in EXAMPLES]


def test_training_rows_repeat_every_example_twenty_times():
    rows = training_rows(EXAMPLES, WORDS, seed=1)
    assert all(rows.count(example) == 20 for example in EXAMPLES)


def test_training_rows_are_the_same_for_the_same_seed_only():
    assert training_rows(EXAMPLES, WORDS, seed=1) == training_rows(EXAMPLES, WORDS, seed=1)
    assert training_rows(EXAMPLES, WORDS, seed=1) != training_rows(EXAMPLES, WORDS, seed=2)


def test_made_up_closings_join_two_example_closings():
    doubles = [text for text, closing in made_up(training_rows(EXAMPLES, WORDS, seed=1)) if closing]
    assert len(doubles) > 500
    for text in doubles:
        assert any(
            text == first + gap + second
            for first in CLOSINGS
            for second in CLOSINGS
            for gap in (" ", ", ", ". ")
            if first != second
        ), text


def test_made_up_needs_reply_rows_are_a_closing_with_something_extra():
    mixed = [
        text for text, closing in made_up(training_rows(EXAMPLES, WORDS, seed=1)) if not closing
    ]
    assert len(mixed) > 1500
    known, unknown = 0, 0
    for text in mixed:
        assert "?" not in text, text
        starts = [first for first in CLOSINGS if text.startswith(first) and len(text) > len(first)]
        assert starts, text
        extra = set(re.findall(r"[a-z]+", text[len(max(starts, key=len)) :])) - {"and", "pls"}
        if extra <= set(WORDS):
            known += 1
        else:
            unknown += 1
    assert known > 300
    assert unknown > 300


def test_a_word_used_in_a_closing_is_never_the_extra_part():
    rows = training_rows(EXAMPLES, ["thanks", "lot", *WORDS], seed=1)
    for text, closing in made_up(rows):
        if not closing:
            start = max((first for first in CLOSINGS if text.startswith(first)), key=len)
            extra = re.findall(r"[a-z]+", text[len(start) :])
            assert "thanks" not in extra, text
            assert "lot" not in extra, text


def test_document_words_are_the_long_words_of_the_markdown_files(tmp_path):
    (tmp_path / "a.md").write_text("# Exam Fee\n\nThe late fee is 500 rupees.", encoding="utf-8")
    (tmp_path / "b.md").write_text("Revaluation results, and the exam fee.", encoding="utf-8")
    (tmp_path / "c.txt").write_text("ignored words here", encoding="utf-8")
    assert document_words(tmp_path) == ["exam", "late", "results", "revaluation", "rupees"]


@pytest.fixture(autouse=True)
def short_training(monkeypatch):
    monkeypatch.setattr("scripts.train.closing.STEPS", 600)


def trained(seed=1):
    return train(FakeEmbedder(), EXAMPLES, WORDS, seed=seed, examples_digest="abc")


class Remembering(FakeEmbedder):
    def __init__(self):
        self.seen = []

    def embed_query(self, text):
        self.seen.append(text)
        return super().embed_query(text)


def test_each_member_learns_from_its_own_made_up_rows(monkeypatch):
    import scripts.train.closing as training

    fitted = []
    real_fit = training.fit_member

    def spy(vectors, labels, seed):
        fitted.append((np.array(vectors), np.array(labels), seed))
        return real_fit(vectors, labels, seed)

    monkeypatch.setattr(training, "fit_member", spy)
    embedder = Remembering()
    train(embedder, EXAMPLES, WORDS, seed=3, examples_digest="abc")
    assert [seed for _, _, seed in fitted] == [3, 4, 5, 6, 7]
    plain = FakeEmbedder()
    for member, (vectors, labels, _) in enumerate(fitted):
        rows = training_rows(EXAMPLES, WORDS, seed=3 + member)
        assert labels.tolist() == [float(closing) for _, closing in rows]
        wanted = np.array([plain.embed_query(text) for text, _ in rows])
        assert vectors.shape == wanted.shape
        assert np.allclose(vectors, wanted)
    assert len(embedder.seen) == len(set(embedder.seen))


CHAT = [
    ("thanks for the help", True),
    ("that is all i needed for today thank you so much goodbye", True),
    ("find me a hotel", False),
]


def test_chat_rows_are_loaded_cleaned_with_no_reply_as_a_closing(tmp_path):
    path = tmp_path / "train.jsonl"
    rows = [
        {"text": "Thanks a lot!", "label": "none"},
        {"text": "Find me a hotel.", "label": "reply"},
    ]
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    assert load_chat_rows(path) == [("thanks a lot", True), ("find me a hotel", False)]


def test_chat_rows_get_made_up_rows_from_their_short_closings():
    rows = chat_training_rows(CHAT, WORDS, seed=1)
    made = rows[len(CHAT) :]
    assert rows[: len(CHAT)] == CHAT
    assert len(made) == 2000
    assert all(not closing for _, closing in made)
    assert all(text.startswith("thanks for the help") for text, _ in made)
    assert all(text != "thanks for the help" for text, _ in made)
    assert rows == chat_training_rows(CHAT, WORDS, seed=1)
    assert rows != chat_training_rows(CHAT, WORDS, seed=2)


def test_chat_rows_join_the_rows_of_each_member(monkeypatch):
    import scripts.train.closing as training

    fitted = []

    def spy(vectors, labels, seed):
        fitted.append(labels.tolist())
        return (np.zeros((vectors.shape[1], 64)), np.zeros(64), np.zeros(64), 0.0)

    monkeypatch.setattr(training, "fit_member", spy)
    train(FakeEmbedder(), EXAMPLES, WORDS, seed=3, examples_digest="abc", chat_rows=CHAT)
    pool = training.extra_pool(EXAMPLES, WORDS)
    for member, labels in enumerate(fitted):
        rows = training_rows(EXAMPLES, WORDS, seed=3 + member)
        rows += chat_training_rows(CHAT, pool, seed=3 + member)
        assert labels == [float(closing) for _, closing in rows]
    assert len(fitted) == 5


def test_the_trained_model_tells_closings_from_real_messages():
    model = trained()
    judge = StoredClosingJudge(FakeEmbedder(), model)
    for text in CLOSINGS:
        assert 0.6 < judge.score(text) <= 1.0, text
    for text, closing in EXAMPLES:
        if not closing:
            assert 0.0 <= judge.score(text) < 0.2, text
    assert judge.score("thanks bye") > 0.8
    assert judge.score("thanks timetable") < 0.2
    assert judge.score("ok thanks, backlog") < 0.2
    assert judge.score("thanks frumious") < 0.2
    assert type(judge.score("thanks")) is float
    assert model.embedding_model == "fake-embedder"
    assert model.examples_digest == "abc"


def test_training_is_the_same_for_the_same_seed():
    first = StoredClosingJudge(FakeEmbedder(), trained())
    second = StoredClosingJudge(FakeEmbedder(), trained())
    assert first.score("thanks a lot") == second.score("thanks a lot")


def test_a_saved_model_scores_the_same_after_loading(tmp_path):
    model = trained()
    model.save(tmp_path / "model.npz")
    loaded = ClosingModel.load(tmp_path / "model.npz")
    assert loaded.embedding_model == "fake-embedder"
    assert loaded.examples_digest == "abc"
    before = StoredClosingJudge(FakeEmbedder(), model)
    after = StoredClosingJudge(FakeEmbedder(), loaded)
    for text in ("thanks", "got it", "result date", "thanks timetable"):
        assert after.score(text) == pytest.approx(before.score(text), abs=1e-5)


def test_a_missing_model_file_stops_the_load(tmp_path):
    with pytest.raises(FileNotFoundError):
        ClosingModel.load(tmp_path / "none.npz")


def test_the_judge_refuses_a_model_made_for_another_embedder():
    other = replace(trained(), embedding_model="some-other-model")
    with pytest.raises(ValueError) as refusal:
        StoredClosingJudge(FakeEmbedder(), other)
    assert "some-other-model" in str(refusal.value)
    assert "fake-embedder" in str(refusal.value)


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


def test_a_score_is_the_lowest_of_the_members():
    judge = StoredClosingJudge(FakeEmbedder(), members([2.0, -1.0, 0.5]))
    assert judge.score("thanks") == pytest.approx(sigmoid(-1.0))
    assert StoredClosingJudge(FakeEmbedder(), members([3.0])).score("x") == pytest.approx(
        sigmoid(3.0)
    )


def test_training_gives_five_members_that_differ():
    model = trained()
    assert model.hidden_weights.shape == (5, EMBEDDING_DIM, 64)
    assert model.hidden_bias.shape == (5, 64)
    assert model.output_weights.shape == (5, 64)
    assert model.output_bias.shape == (5,)
    assert not np.allclose(model.hidden_weights[0], model.hidden_weights[1])


def test_the_stored_judge_never_trains_and_embeds_once_for_a_score():
    model = trained()
    embedder = Counting()
    judge = StoredClosingJudge(embedder, model)
    assert embedder.calls == 0
    judge.score("thanks")
    assert embedder.calls == 1
    judge.score("bye")
    assert embedder.calls == 2


def test_real_parts_use_the_stored_judge(settings):
    assert isinstance(build_parts(settings, fake=False).closing_judge, StoredClosingJudge)


def test_the_model_in_the_repo_was_trained_on_the_examples_in_the_repo(settings):
    model = ClosingModel.load(HIGH_FIVE / "weights.npz")
    assert model.embedding_model == settings.embedding_model
    assert model.examples_digest == digest(HIGH_FIVE / "examples.json")
    assert model.output_bias.shape == (5,)


def test_no_word_list_stops_a_reaction(pool, settings, config):
    assert "closing_veto_words" not in Config.model_fields
    assert "veto" not in (ROOT / "backend" / "config.yaml").read_text(encoding="utf-8")
    asker = make_asker(pool, settings, config, Always())
    assert kind_of(asker, "thanks why") == "closing"


def test_the_digest_follows_the_file(tmp_path):
    path = tmp_path / "rows.json"
    path.write_text("[1]", encoding="utf-8")
    first = digest(path)
    assert first == digest(path)
    assert re.fullmatch(r"[0-9a-f]{64}", first)
    path.write_text("[2]", encoding="utf-8")
    assert digest(path) != first


def test_the_running_app_holds_no_training_code():
    import app.adapters.closing_judge as judge_module
    import app.asking.closing as rule_module

    assert not hasattr(judge_module, "TrainedClosingJudge")
    assert not hasattr(judge_module, "train")
    assert not hasattr(rule_module, "load_examples")


@pytest.fixture(scope="module")
def real_rule():
    return ClosingRule(build_parts(Settings(), fake=False).closing_judge, load_config())


@pytest.mark.model
@pytest.mark.parametrize(
    "text",
    [
        "thnks",
        "thanks macha",
        "tq",
        "ok thanks",
        "thanks buddy",
        "ok bye",
        "got it, thanks",
        "no thanks",
    ],
)
def test_the_model_in_the_repo_gives_closings_the_reaction(real_rule, text):
    assert real_rule.closes(text)


@pytest.mark.model
@pytest.mark.parametrize(
    "text",
    [
        "thanks bro, results",
        "thanks bro, sylabus",
        "thanks sir cutof",
        "thanks bro, grace marks",
        "great, results",
        "thanks, sgpa",
        "thanks noted, results",
        "thanks, when is the exam",
        "thanks why",
        "TELL more",
        "ok when",
        "thanks but",
        "Wrong, thanks",
        "ok also",
        "thanks explain",
        "ok send",
        "need it",
        "whom then",
        "whose turn",
        "could you",
        "ok wait",
        "can't thanks",
        "thanks tell me more",
        "that didn't help",
        "ok thanks one more doubt",
        "hi",
    ],
)
def test_the_model_in_the_repo_replies_to_what_needs_a_reply(real_rule, text):
    assert not real_rule.closes(text)


def test_the_examples_are_loaded_cleaned():
    path = HIGH_FIVE / "examples.json"
    loaded = load_examples(path)
    assert len(loaded) == len(json.loads(path.read_text()))
    assert all(type(text) is str and type(closing) is bool for text, closing in loaded)
    assert all(text == clean(text) for text, _ in loaded)
    assert ("thanks", True) in loaded
    assert ("what is the revaluation fee", False) in loaded


SORRY = "Sorry, I am not sure about this. Please ask the exam section."
NO_DOCUMENTS = "There are no documents for your semester yet. Ask the exam section."
AFTER_NO_ANSWER = {
    "kind": "closing_unanswered",
    "message": "No problem. The exam section can help with that question.",
    "path": "clarify",
}


@pytest.mark.parametrize(
    "question",
    [
        "thanks\uff1f",
        "\u00bfthanks",
        "thanks\u061f",
        "thanks \u2753",
        "thanks \u2754",
        "ok \u2048",
        "ok \u2049",
        "thanks\ufe56",
        "thanks\u037e",
        "ok \u2047",
    ],
)
def test_every_kind_of_question_mark_stops_the_reaction(pool, settings, config, question):
    assert kind_of(make_asker(pool, settings, config, Always()), question) != "closing"


@pytest.mark.parametrize(
    "question",
    [
        "\U0001f44d",
        "\U0001f64f",
        " \U0001f44d\U0001f44d ",
        "\U0001f44d\U0001f3fd",
        "\U0001f64f \U0001f44d",
        "\u2764\ufe0f",
        "\u2764",
        "\u270c\ufe0f",
        "\U0001f44c\U0001f642\U0001f60a\U0001f91d",
    ],
)
def test_a_closing_emoji_alone_gets_the_reaction_without_the_judge(
    pool, settings, config, question
):
    asker = make_asker(pool, settings, config, NeverAsked())
    assert ask(asker, question) == [("fallback", CLOSING)]
    assert logged(pool, question)[-1] == ("clarify", "closing", 0)


def test_other_signs_alone_are_still_an_empty_question(pool, settings, config):
    asker = make_asker(pool, settings, config, Always())
    assert kind_of(asker, "\u2753") == "empty"
    assert kind_of(asker, "\U0001f389") == "empty"
    assert kind_of(asker, "\U0001f44d\u2753") == "empty"
    assert kind_of(asker, "   ") == "empty"
    assert kind_of(asker, "\U0001f3fd") == "empty"
    assert kind_of(asker, "\ufe0f") == "empty"
    assert kind_of(asker, "\U0001f44d" * 501) == "empty"


def test_the_closing_emoji_are_in_the_config():
    wanted = "\U0001f44d\U0001f64f\U0001f44c\U0001f642\U0001f60a\U0001f91d\u270c\u2764"
    assert set(wanted) <= set(load_config().closing_emoji)


def test_a_waving_hand_is_a_greeting_and_not_a_closing(pool, settings, config):
    assert "\U0001f44b" not in load_config().closing_emoji
    asker = make_asker(pool, settings, load_config(), Always())
    assert kind_of(asker, "\U0001f44b") == "empty"
    assert kind_of(asker, "\U0001f44b\U0001f3fd") == "empty"
    assert kind_of(asker, "\U0001f44d\U0001f44b") == "empty"


def ask_after(asker, question, previous):
    return [(event.kind, event.data) for event in asker.ask(question, CS5, previous)]


@pytest.mark.parametrize(
    "previous", ["Is this for the regular exam?", "Which one\uff1f  ", "Do you mean CS \u2753\n"]
)
def test_an_answer_to_the_assistants_question_is_not_a_closing(pool, settings, config, previous):
    asker = make_asker(pool, settings, config, Always())
    events = ask_after(asker, "ok", previous)
    assert events[0][1]["kind"] != "closing"
    assert ask_after(asker, "\U0001f44d", previous)[0][1]["kind"] == "empty"


def test_a_closing_after_a_plain_reply_gets_the_reaction(pool, settings, config):
    asker = make_asker(pool, settings, config, Always())
    assert ask_after(asker, "ok thanks", "The late fee is Rs 750.") == [("fallback", CLOSING)]
    assert ask_after(asker, "ok thanks", None) == [("fallback", CLOSING)]
    assert ask_after(asker, "ok thanks", "") == [("fallback", CLOSING)]


NOT_GIVEN = "The document does not give this detail. Please ask the exam section."


@pytest.mark.parametrize("previous", [SORRY, NO_DOCUMENTS, NOT_GIVEN, f"  {SORRY}\n"])
def test_a_closing_after_no_answer_gets_a_short_text(pool, settings, config, previous):
    asker = make_asker(pool, settings, config, Always())
    question = "ok thanks anyway"
    assert ask_after(asker, question, previous) == [("fallback", AFTER_NO_ANSWER)]
    assert logged(pool, question)[-1] == ("clarify", "closing_unanswered", 0)
    assert ask_after(asker, "\U0001f64f", previous) == [("fallback", AFTER_NO_ANSWER)]
    unsure = make_asker(pool, settings, config, FakeClosingJudge({}))
    assert ask_after(unsure, "why now", previous)[0][1]["kind"] != "closing_unanswered"


def test_the_api_takes_the_previous_reply(client):
    who = {"scheme": "2022", "semester": 5, "branch": "CS"}
    plain = client.post("/api/ask", json={"question": "\U0001f44d", **who})
    assert plain.status_code == 200
    assert '"closing"' in plain.text
    after = client.post(
        "/api/ask",
        json={"question": "\U0001f44d", "previous_reply": "Is it the 2022 scheme?", **who},
    )
    assert after.status_code == 200
    assert '"closing"' not in after.text
    empty = client.post("/api/ask", json={"question": "\U0001f44d", "previous_reply": None, **who})
    assert '"closing"' in empty.text
    full = client.post("/api/ask", json={"question": "hi", "previous_reply": "a" * 4000, **who})
    assert full.status_code == 200
    long = client.post("/api/ask", json={"question": "hi", "previous_reply": "a" * 4001, **who})
    assert long.status_code == 422


def test_the_example_file_is_clean_and_apart_from_the_test_set():
    examples = json.loads((HIGH_FIVE / "examples.json").read_text())
    held_out = json.loads((ROOT / "eval" / "closing-test.json").read_text())
    for rows in (examples, held_out):
        assert all(set(row) == {"text", "closing"} for row in rows)
        assert all(isinstance(row["text"], str) and row["text"].strip() for row in rows)
        assert all(isinstance(row["closing"], bool) for row in rows)
        assert {row["closing"] for row in rows} == {True, False}
        texts = [clean(row["text"]) for row in rows]
        assert len(texts) == len(set(texts))
    assert not {clean(row["text"]) for row in examples} & {clean(row["text"]) for row in held_out}


def test_the_test_complaints_are_apart_from_the_examples_and_the_test_set():
    complaints = json.loads((ROOT / "eval" / "closing-complaints.json").read_text())
    texts = [clean(row["text"]) for row in complaints]
    assert len(texts) == len(set(texts)) == 60
    assert all(set(row) == {"text", "closing"} and row["closing"] is False for row in complaints)
    assert all("?" not in row["text"] for row in complaints)
    for name in ("backend/models/high-five/examples.json", "eval/closing-test.json"):
        others = {clean(row["text"]) for row in json.loads((ROOT / name).read_text())}
        assert not set(texts) & others, name


@pytest.mark.model
def test_the_model_in_the_repo_replies_to_every_test_complaint(real_rule):
    complaints = json.loads((ROOT / "eval" / "closing-complaints.json").read_text())
    assert [row["text"] for row in complaints if real_rule.closes(row["text"])] == []
