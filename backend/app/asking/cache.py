import threading
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from psycopg import Connection

from app.audience import Audience, narrowness, within


@dataclass
class CachedAnswer:
    id: int
    audience: Audience
    text: str
    sources: list[dict]
    expires_at: datetime | None
    hit_count: int
    blocks: list[Audience]


class AnswerCache:
    def __init__(self, capacity: int) -> None:
        self._capacity = capacity
        self._groups: dict[str, list[CachedAnswer]] = {}
        self._generation = 0
        self._lock = threading.Lock()

    def _size(self) -> int:
        return sum(len(group) for group in self._groups.values())

    def get(self, cleaned: str) -> list[CachedAnswer] | None:
        with self._lock:
            return self._groups.get(cleaned)

    def generation(self) -> int:
        with self._lock:
            return self._generation

    def put_if_current(self, cleaned: str, answers: list[CachedAnswer], seen: int) -> None:
        with self._lock:
            if self._generation != seen:
                self._groups.pop(cleaned, None)
                return
            self._groups[cleaned] = list(answers)
            others = sorted(
                (key for key in self._groups if key != cleaned),
                key=lambda key: sum(answer.hit_count for answer in self._groups[key]),
            )
            for key in others:
                if self._size() <= self._capacity:
                    break
                del self._groups[key]

    def forget(self, answer_ids: Iterable[int]) -> None:
        ids = set(answer_ids)
        with self._lock:
            self._generation += 1
            for key in [
                key
                for key, group in self._groups.items()
                if any(answer.id in ids for answer in group)
            ]:
                del self._groups[key]


def load(conn: Connection, cleaned: str) -> list[CachedAnswer]:
    rows = conn.execute(
        "select a.id, a.scheme, a.semester, a.branch, a.answer_text, a.expires_at, a.hit_count "
        "from answers a where a.is_valid and exists (select 1 from question_variants q "
        "where q.answer_id = a.id and q.cleaned_text = %s) order by a.id",
        (cleaned,),
    ).fetchall()
    ids = [row[0] for row in rows]
    sources: dict[int, list[dict]] = {answer_id: [] for answer_id in ids}
    for answer_id, title, issued_on, page_no, sample in conn.execute(
        "select s.answer_id, d.title, d.issued_on, c.page_no, d.is_sample from answer_sources s "
        "join chunks c on c.id = s.chunk_id join documents d on d.id = c.document_id "
        "where s.answer_id = any(%s) order by s.chunk_id",
        (ids,),
    ):
        sources[answer_id].append(
            {"title": title, "issued_on": issued_on, "page_no": page_no, "sample": sample}
        )
    blocks: dict[int, list[Audience]] = {answer_id: [] for answer_id in ids}
    for answer_id, *audience in conn.execute(
        "select b.answer_id, c.scheme, c.semester, c.branch from answer_blocks b "
        "join chunks c on c.id = b.chunk_id "
        "where b.answer_id = any(%s) and c.status = 'approved' order by b.chunk_id",
        (ids,),
    ):
        blocks[answer_id].append(Audience(*audience))
    return [
        CachedAnswer(
            row[0], Audience(*row[1:4]), row[4], sources[row[0]], row[5], row[6], blocks[row[0]]
        )
        for row in rows
    ]


def usable(answer: CachedAnswer, student: Audience, now: datetime) -> bool:
    return within(student, answer.audience) and (
        answer.expires_at is None or answer.expires_at > now
    )


def pick(answers: list[CachedAnswer], student: Audience, now: datetime) -> CachedAnswer | None:
    left = [
        answer
        for answer in answers
        if usable(answer, student, now) and not any(within(student, b) for b in answer.blocks)
    ]
    if not left:
        return None
    best = max(narrowness(answer.audience) for answer in left)
    narrowest = {answer.id: answer for answer in left if narrowness(answer.audience) == best}
    return next(iter(narrowest.values())) if len(narrowest) == 1 else None
