from dataclasses import dataclass

from app.adapters.ports import ClosingJudge
from app.asking.clean import clean
from app.asking.screen import MAX_LENGTH
from app.config import Config

QUESTION_MARKS = frozenset("?\u00bf\u061f\u037e\u2753\u2754\u2047\u2048\u2049\uff1f\ufe56")
EMOJI_EXTRAS = frozenset("\ufe0f\U0001f3fb\U0001f3fc\U0001f3fd\U0001f3fe\U0001f3ff")
NETWORKS = "ABCDE"


@dataclass(frozen=True)
class ClosingDecision:
    closes: bool
    rule: str
    cleaned: str | None = None
    scores: tuple[float, ...] | None = None


def ends_asking(reply: str) -> bool:
    return reply.strip()[-1:] in QUESTION_MARKS


def closing_log_data(
    question: str, decision: ClosingDecision, cut_off: float, model_version: str
) -> dict:
    scores = decision.scores and dict(zip(NETWORKS, decision.scores, strict=True))
    return {
        "original": question,
        "cleaned": decision.cleaned,
        "rule": decision.rule,
        "scores": scores,
        "votes": scores and {name: score >= cut_off for name, score in scores.items()},
        "cut_off": cut_off,
        "decision": "thumbs_up" if decision.closes else "reply",
        "model_version": model_version,
    }


class ClosingRule:
    def __init__(self, judge: ClosingJudge, config: Config) -> None:
        self._judge = judge
        self._minimum = config.closing_min
        self._emoji = frozenset(config.closing_emoji)

    def closes(self, question: str, previous_reply: str | None = None) -> bool:
        return self.decide(question, previous_reply).closes

    def decide(self, question: str, previous_reply: str | None = None) -> ClosingDecision:
        if previous_reply and ends_asking(previous_reply):
            return ClosingDecision(False, "previous_reply_asks")
        if self._emoji_only(question):
            return ClosingDecision(True, "emoji_only")
        if not any(char.isalnum() for char in question):
            return ClosingDecision(False, "no_letters")
        if len(question) > MAX_LENGTH:
            return ClosingDecision(False, "too_long")
        if QUESTION_MARKS.intersection(question):
            return ClosingDecision(False, "question_mark")
        cleaned = clean(question)
        scores = self._judge.member_scores(cleaned)
        closes = all(score >= self._minimum for score in scores)
        return ClosingDecision(closes, "model", cleaned, scores)

    def _emoji_only(self, question: str) -> bool:
        left = [char for char in question if not char.isspace() and char not in EMOJI_EXTRAS]
        return bool(left) and len(question) <= MAX_LENGTH and self._emoji.issuperset(left)
