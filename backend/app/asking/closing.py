from app.adapters.ports import ClosingJudge
from app.asking.clean import clean
from app.asking.screen import MAX_LENGTH
from app.config import Config

QUESTION_MARKS = frozenset("?\u00bf\u061f\u037e\u2753\u2754\u2047\u2048\u2049\uff1f\ufe56")
EMOJI_EXTRAS = frozenset("\ufe0f\U0001f3fb\U0001f3fc\U0001f3fd\U0001f3fe\U0001f3ff")


def ends_asking(reply: str) -> bool:
    return reply.strip()[-1:] in QUESTION_MARKS


class ClosingRule:
    def __init__(self, judge: ClosingJudge, config: Config) -> None:
        self._judge = judge
        self._minimum = config.closing_min
        self._emoji = frozenset(config.closing_emoji)

    def closes(self, question: str, previous_reply: str | None = None) -> bool:
        if previous_reply and ends_asking(previous_reply):
            return False
        if self._emoji_only(question):
            return True
        if (
            not any(char.isalnum() for char in question)
            or len(question) > MAX_LENGTH
            or QUESTION_MARKS.intersection(question)
        ):
            return False
        cleaned = clean(question)
        return self._judge.score(cleaned) >= self._minimum

    def _emoji_only(self, question: str) -> bool:
        left = [char for char in question if not char.isspace() and char not in EMOJI_EXTRAS]
        return bool(left) and len(question) <= MAX_LENGTH and self._emoji.issuperset(left)
