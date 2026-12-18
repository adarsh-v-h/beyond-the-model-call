import pytest

from app.audience import Audience, narrower, narrowness, within

ALL = Audience("all", "all", "all")
SEM5 = Audience("2022", "5", "all")
CS5 = Audience("2022", "5", "CS")
EC5 = Audience("2022", "5", "EC")
CS_ANY = Audience("all", "all", "CS")


@pytest.mark.parametrize(
    ("a", "b", "result"),
    [
        (CS5, SEM5, True),
        (CS5, ALL, True),
        (CS5, CS_ANY, True),
        (CS5, CS5, True),
        (SEM5, CS5, False),
        (EC5, CS5, False),
        (CS_ANY, SEM5, False),
        (ALL, SEM5, False),
    ],
)
def test_within(a, b, result):
    assert within(a, b) is result


def test_narrower_excludes_the_same_audience():
    assert narrower(CS5, SEM5)
    assert not narrower(CS5, CS5)
    assert not narrower(SEM5, CS5)
    assert not narrower(EC5, CS5)


def test_narrowness_counts_set_fields():
    assert [narrowness(x) for x in (ALL, CS_ANY, SEM5, CS5)] == [0, 1, 2, 3]
