from datetime import UTC, datetime, timedelta

from app.asking.cache import AnswerCache, CachedAnswer, pick
from app.audience import Audience

NOW = datetime(2026, 12, 18, 9, 0, tzinfo=UTC)
CS5 = Audience("2022", "5", "CS")
EC5 = Audience("2022", "5", "EC")
SEM5 = Audience("2022", "5", "all")
ALL = Audience("all", "all", "all")


def entry(answer_id, audience, hits=0, expires=None, blocks=()):
    return CachedAnswer(answer_id, audience, f"answer {answer_id}", [], expires, hits, list(blocks))


def test_pick_takes_the_narrowest_answer_that_fits():
    answers = [entry(1, ALL), entry(2, SEM5), entry(3, EC5)]
    assert pick(answers, CS5, NOW).id == 2
    assert pick(answers, EC5, NOW).id == 3
    assert pick([entry(3, EC5)], CS5, NOW) is None


def test_pick_skips_expired_and_blocked_answers():
    assert pick([entry(1, SEM5, expires=NOW - timedelta(seconds=1))], CS5, NOW) is None
    assert pick([entry(1, SEM5, expires=NOW + timedelta(hours=1))], CS5, NOW).id == 1
    blocked = entry(1, SEM5, blocks=[CS5])
    assert pick([blocked], CS5, NOW) is None
    assert pick([blocked], EC5, NOW).id == 1


def test_pick_gives_nothing_when_two_answers_are_equally_narrow():
    assert pick([entry(1, SEM5), entry(2, Audience("2022", "all", "CS"))], CS5, NOW) is None


def test_cache_groups_forget_and_evict_the_least_asked():
    cache = AnswerCache(capacity=3)
    assert cache.get("late fee") is None
    cache.put_if_current(
        "late fee", [entry(1, ALL, hits=10), entry(2, CS5, hits=10)], cache.generation()
    )
    cache.put_if_current("hall ticket", [entry(3, ALL, hits=1)], cache.generation())
    assert [a.id for a in cache.get("hall ticket")] == [3]
    cache.put_if_current("calculator", [entry(4, ALL, hits=5)], cache.generation())
    assert cache.get("hall ticket") is None
    assert [a.id for a in cache.get("late fee")] == [1, 2]
    assert [a.id for a in cache.get("calculator")] == [4]
    cache.forget([2])
    assert cache.get("late fee") is None
    assert cache.get("calculator") is not None
    cache.put_if_current("empty", [], cache.generation())
    assert cache.get("empty") == []


def test_an_answer_loaded_before_a_forget_is_not_kept():
    cache = AnswerCache(capacity=3)
    seen = cache.generation()
    cache.forget([99])
    cache.put_if_current("late fee", [entry(1, ALL)], seen)
    assert cache.get("late fee") is None

    cache.put_if_current("late fee", [entry(1, CS5)], cache.generation())
    seen = cache.generation()
    cache.forget([99])
    assert [a.id for a in cache.get("late fee")] == [1]
    cache.put_if_current("late fee", [entry(1, CS5), entry(2, EC5)], seen)
    assert cache.get("late fee") is None


def test_an_answer_loaded_with_no_forget_since_is_kept():
    cache = AnswerCache(capacity=3)
    cache.forget([99])
    cache.put_if_current("late fee", [entry(1, ALL)], cache.generation())
    assert [a.id for a in cache.get("late fee")] == [1]
