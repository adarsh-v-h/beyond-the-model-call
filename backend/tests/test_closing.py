import json
from dataclasses import replace
from pathlib import Path

import pytest

from app.adapters.closing_judge import TrainedClosingJudge
from app.adapters.fakes import FakeAnswerModel, FakeClosingJudge, FakeEmbedder
from app.asking.ask import Asker
from app.asking.cache import AnswerCache
from app.asking.clean import clean
from app.asking.closing import load_examples
from app.audience import Audience
from app.config import load_config
from app.parts import build_parts

ROOT = Path(__file__).resolve().parents[2]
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


class Always:
    def score(self, text: str) -> float:
        return 1.0


class NeverAsked:
    def score(self, text: str) -> float:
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
    assert load_config().closing_min == 0.8


def test_the_trained_judge_tells_closings_from_real_messages():
    judge = TrainedClosingJudge(FakeEmbedder(), EXAMPLES)
    for text in ("thanks", "ok thanks", "bye", "got it", "ok bye thanks"):
        assert 0.7 < judge.score(text) <= 1.0, text
    for text in ("when is the exam", "what is the late fee", "hi", "late fee date"):
        assert 0.0 <= judge.score(text) < 0.3, text
    assert judge.score("thanks and what is the fee") < 0.3
    assert judge.score("thanks") < 0.93
    assert type(judge.score("thanks")) is float


def test_the_trained_judge_learns_a_new_example():
    before = TrainedClosingJudge(FakeEmbedder(), EXAMPLES).score("frumious")
    after = TrainedClosingJudge(FakeEmbedder(), [*EXAMPLES, ("frumious", True)]).score("frumious")
    assert 0.3 < before < 0.6
    assert after > 0.7


def test_the_trained_judge_weighs_both_kinds_alike_and_has_an_intercept():
    uneven = [*EXAMPLES, *((f"zq{i} paper code", False) for i in range(12))]
    assert 0.40 < TrainedClosingJudge(FakeEmbedder(), uneven).score("frumious") < 0.49


def test_the_trained_judge_learns_only_when_first_asked():
    embedder = Counting()
    judge = TrainedClosingJudge(embedder, EXAMPLES)
    assert embedder.calls == 0
    judge.score("thanks")
    assert embedder.calls == len(EXAMPLES) + 1
    judge.score("bye")
    assert embedder.calls == len(EXAMPLES) + 2


def test_real_parts_use_the_trained_judge(settings):
    assert isinstance(build_parts(settings, fake=False).closing_judge, TrainedClosingJudge)


def test_the_examples_are_loaded_cleaned():
    path = ROOT / "backend" / "closing_examples.json"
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


def test_the_words_that_stop_a_reaction_are_in_the_config():
    VETO = load_config().closing_veto_words
    assert {"whom", "whose", "could", "wait"} <= set(VETO)
    assert {"why", "when", "what", "how", "where", "which", "who", "tell", "explain"} <= set(VETO)
    assert {"but", "not", "wrong", "also", "give", "send", "show", "need", "want", "can"} <= set(
        VETO
    )
    assert all(word == word.lower().strip() and " " not in word for word in VETO)


@pytest.mark.parametrize(
    "question",
    [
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
    ],
)
def test_a_request_word_stops_the_reaction(pool, settings, config, question):
    assert kind_of(make_asker(pool, settings, config, Always()), question) != "closing"


def test_a_request_word_counts_only_as_a_whole_word(pool, settings, config):
    asker = make_asker(pool, settings, config, Always())
    assert kind_of(asker, "somehow nothing whatever thanks") == "closing"


def test_the_stop_words_come_from_the_config(pool, settings, config):
    plain = config.model_copy(update={"closing_veto_words": ["brillig"]})
    asker = make_asker(pool, settings, plain, Always())
    assert kind_of(asker, "thanks why") == "closing"
    assert kind_of(asker, "thanks brillig") != "closing"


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


@pytest.mark.parametrize("previous", [SORRY, NO_DOCUMENTS, f"  {SORRY}\n"])
def test_a_closing_after_no_answer_gets_a_short_text(pool, settings, config, previous):
    asker = make_asker(pool, settings, config, Always())
    question = "ok thanks anyway"
    assert ask_after(asker, question, previous) == [("fallback", AFTER_NO_ANSWER)]
    assert logged(pool, question)[-1] == ("clarify", "closing_unanswered", 0)
    assert ask_after(asker, "\U0001f64f", previous) == [("fallback", AFTER_NO_ANSWER)]
    assert ask_after(asker, "why now", previous)[0][1]["kind"] != "closing_unanswered"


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
    examples = json.loads((ROOT / "backend" / "closing_examples.json").read_text())
    held_out = json.loads((ROOT / "eval" / "closing-test.json").read_text())
    for rows in (examples, held_out):
        assert all(set(row) == {"text", "closing"} for row in rows)
        assert all(isinstance(row["text"], str) and row["text"].strip() for row in rows)
        assert all(isinstance(row["closing"], bool) for row in rows)
        assert {row["closing"] for row in rows} == {True, False}
        texts = [clean(row["text"]) for row in rows]
        assert len(texts) == len(set(texts))
    assert not {clean(row["text"]) for row in examples} & {clean(row["text"]) for row in held_out}
