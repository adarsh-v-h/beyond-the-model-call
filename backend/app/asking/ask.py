import re
import threading
import time
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field, fields
from datetime import date, datetime, timedelta, timezone

import numpy as np
from psycopg import Connection
from psycopg_pool import ConnectionPool

from app.adapters.ports import ModelError
from app.asking.cache import AnswerCache, CachedAnswer, load, pick, usable
from app.asking.clean import clean
from app.asking.prompt import NOT_FOUND, build_prompt, parse_reply
from app.asking.retrieve import Hit, audience_params, fits, search
from app.asking.screen import screen
from app.audience import ALL, Audience, narrower, within
from app.config import Config
from app.parts import Parts

INDIA = timezone(timedelta(hours=5, minutes=30))
HOLD_CHARACTERS = 12
SOON = re.compile(r"\b(today|tomorrow|tonight|next|upcoming|this week)\b")
NO_DOCUMENTS = "There are no documents for your semester yet. Please ask the exam section."
NOT_FOUND_MESSAGE = "I could not find this in the exam documents. Please ask the exam section."
BUSY = "The answer service is busy. Please try again in a minute."


@dataclass(frozen=True)
class Event:
    kind: str
    data: dict


@dataclass(frozen=True)
class _Outcome:
    path: str
    events: list[Event]
    answer_id: int | None = None


@dataclass
class _Log:
    path: str = "error"
    best_score: float | None = None
    answer_id: int | None = None
    calls: list[str] = field(default_factory=list)


class _Flight:
    def __init__(self) -> None:
        self.done = threading.Event()
        self.outcome: _Outcome | None = None


def _fallback(kind: str, message: str, path: str) -> Event:
    return Event("fallback", {"kind": kind, "message": message, "path": path})


def _not_found() -> Event:
    return _fallback("not_found", NOT_FOUND_MESSAGE, "fallback")


def _error() -> _Outcome:
    return _Outcome("error", [_fallback("error", BUSY, "error")])


def _source(title: str, issued_on: date | None, page_no: int | None) -> dict:
    return {
        "title": title,
        "issued_on": issued_on.isoformat() if issued_on else None,
        "page_no": page_no,
    }


def _answered(answer_id: int | None, text: str, sources: list[dict], path: str) -> list[Event]:
    done = {"answer_id": answer_id, "answer": text, "sources": sources, "path": path}
    return [Event("token", {"text": text}), Event("done", done)]


def _cached_events(answer: CachedAnswer, path: str) -> list[Event]:
    sources = [_source(**source) for source in answer.sources]
    return _answered(answer.id, answer.text, sources, path)


def _ready(text: str) -> bool:
    head = text.strip()
    return (
        len(text) >= HOLD_CHARACTERS
        and not head.startswith(NOT_FOUND)
        and not NOT_FOUND.startswith(head)
    )


def _unanswered(conn: Connection, question: str, student: Audience) -> None:
    conn.execute(
        "insert into unanswered (question_text, scheme, semester, branch) "
        "values (%(question)s, %(scheme)s, %(semester)s, %(branch)s) "
        "on conflict (question_text, scheme, semester, branch) "
        "do update set asked_count = unanswered.asked_count + 1",
        {**audience_params(student), "question": question},
    )


class Asker:
    def __init__(
        self, pool: ConnectionPool, parts: Parts, config: Config, cache: AnswerCache
    ) -> None:
        self._pool = pool
        self._parts = parts
        self._config = config
        self._cache = cache
        self._flights: dict[tuple[Audience, str], _Flight] = {}
        self._lock = threading.Lock()

    def ask(self, question: str, student: Audience) -> Iterator[Event]:
        started = time.monotonic()
        log = _Log()
        yield from self._ask(question, student, log)
        with self._pool.connection() as conn:
            conn.execute(
                "insert into query_log (question_text, scheme, semester, branch, path, "
                "model_calls, best_score, answer_id, ms) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    question,
                    student.scheme,
                    student.semester,
                    student.branch,
                    log.path,
                    len(log.calls),
                    log.best_score,
                    log.answer_id,
                    round((time.monotonic() - started) * 1000),
                ),
            )
            conn.commit()

    def _ask(self, question: str, student: Audience, log: _Log) -> Iterator[Event]:
        screened = screen(question, int(student.semester))
        if screened is not None:
            log.path = "clarify"
            yield _fallback(screened.kind, screened.message, "clarify")
            return
        cleaned = clean(question)
        now = self._parts.clock.now()
        answers = self._answers(cleaned)
        chosen = pick(answers, student, now)
        if chosen is not None:
            self._hit(chosen)
            log.path, log.answer_id = "exact", chosen.id
            yield from _cached_events(chosen, "exact")
            return
        blockers = [
            block
            for answer in answers
            if usable(answer, student, now)
            for block in answer.blocks
            if within(student, block)
        ]
        with self._pool.connection() as conn:
            if self._reported(conn, cleaned, student):
                event = _not_found()
            else:
                vector = self._parts.embedder.embed_query(question)
                hits = search(
                    conn, vector, student, self._parts.embedder.model_name, self._config.top_k
                )
                log.best_score = hits[0].score if hits else None
                sent = [hit for hit in hits if hit.score >= self._config.retrieve_min]
                event = None if sent else self._missing(conn, question, student)
            conn.commit()
        if event is not None:
            log.path = "fallback"
            yield event
            return
        yield from self._flight(question, cleaned, vector, student, sent, blockers, now, log)

    def _flight(
        self,
        question: str,
        cleaned: str,
        vector: np.ndarray,
        student: Audience,
        sent: list[Hit],
        blockers: list[Audience],
        now: datetime,
        log: _Log,
    ) -> Iterator[Event]:
        key = (student, cleaned)
        with self._lock:
            flight = self._flights.get(key)
            late = None if flight else pick(self._cache.get(cleaned) or [], student, now)
            if flight is None and late is None:
                flight = self._flights[key] = _Flight()
                leader = True
            else:
                leader = False
        if leader:
            try:
                flight.outcome = yield from self._call(
                    question, cleaned, vector, student, sent, blockers, log
                )
            finally:
                with self._lock:
                    del self._flights[key]
                flight.done.set()
            log.path, log.answer_id = flight.outcome.path, flight.outcome.answer_id
            yield flight.outcome.events[-1]
            return
        if late is not None:
            outcome = _Outcome("new", _cached_events(late, "new"), late.id)
        elif flight.done.wait(self._config.flight_wait_seconds) and flight.outcome:
            outcome = flight.outcome
        else:
            outcome = _error()
        log.path, log.answer_id = outcome.path, outcome.answer_id
        yield from outcome.events

    def _answers(self, cleaned: str) -> list[CachedAnswer]:
        answers = self._cache.get(cleaned)
        if answers is None:
            with self._pool.connection() as conn:
                answers = load(conn, cleaned)
                conn.commit()
            if answers:
                self._cache.put(cleaned, answers)
        return answers

    def _hit(self, answer: CachedAnswer) -> None:
        answer.hit_count += 1
        with self._pool.connection() as conn:
            conn.execute("update answers set hit_count = hit_count + 1 where id = %s", (answer.id,))
            conn.commit()

    def _reported(self, conn: Connection, cleaned: str, student: Audience) -> bool:
        return (
            conn.execute(
                f"select 1 from question_variants q where q.cleaned_text = %(cleaned)s "
                f"and {fits('q')} and (select count(*) from answer_reports r "
                "where r.answer_id = q.answer_id) >= %(limit)s limit 1",
                {
                    **audience_params(student),
                    "cleaned": cleaned,
                    "limit": self._config.report_limit,
                },
            ).fetchone()
            is not None
        )

    def _missing(self, conn: Connection, question: str, student: Audience) -> Event:
        _unanswered(conn, question, student)
        has_pieces = conn.execute(
            f"select 1 from chunks c where c.status = 'approved' and {fits('c')} limit 1",
            audience_params(student),
        ).fetchone()
        if has_pieces is None:
            return _fallback("no_documents", NO_DOCUMENTS, "fallback")
        return _not_found()

    def _call(
        self,
        question: str,
        cleaned: str,
        vector: np.ndarray,
        student: Audience,
        sent: list[Hit],
        blockers: list[Audience],
        log: _Log,
    ) -> Iterator[Event]:
        today = self._parts.clock.now().astimezone(INDIA).date()
        system, user = build_prompt(question, sent, student, today)
        text = ""
        streaming = False
        try:
            for piece in self._parts.answer_model.stream(system, user, log.calls):
                text += piece
                if streaming:
                    yield Event("token", {"text": piece})
                elif _ready(text):
                    streaming = True
                    yield Event("token", {"text": text})
        except ModelError:
            return _error()
        reply = parse_reply(text, len(sent))
        if reply.kind == "not_found":
            with self._pool.connection() as conn:
                _unanswered(conn, question, student)
                conn.commit()
            return _Outcome("fallback", [_not_found()])
        if reply.kind == "bad":
            return _Outcome("new", _answered(None, reply.answer, [], "new"))
        cited = sorted({sent[number - 1] for number in reply.sources}, key=lambda hit: hit.chunk_id)
        answer_id = self._save(
            question, cleaned, vector, student, sent, cited, blockers, reply.answer
        )
        sources = [_source(hit.title, hit.issued_on, hit.page_no) for hit in cited]
        return _Outcome("new", _answered(answer_id, reply.answer, sources, "new"), answer_id)

    def _save(
        self,
        question: str,
        cleaned: str,
        vector: np.ndarray,
        student: Audience,
        sent: list[Hit],
        cited: list[Hit],
        blockers: list[Audience],
        text: str,
    ) -> int | None:
        with self._pool.connection() as conn:
            answer_id = self._write(
                conn, question, cleaned, vector, student, sent, cited, blockers, text
            )
            if answer_id is not None:
                self._cache.put(cleaned, load(conn, cleaned))
                conn.commit()
        return answer_id

    def _write(
        self,
        conn: Connection,
        question: str,
        cleaned: str,
        vector: np.ndarray,
        student: Audience,
        sent: list[Hit],
        cited: list[Hit],
        blockers: list[Audience],
        text: str,
    ) -> int | None:
        with conn.transaction():
            rows = conn.execute(
                "select status, category, valid_until from chunks where id = any(%s) "
                "order by id for share",
                ([hit.chunk_id for hit in cited],),
            ).fetchall()
            if len(rows) < len(cited) or any(row[0] != "approved" for row in rows):
                return None
            wide = [hit.audience for hit in sent] + blockers
            audience = Audience(
                *(
                    getattr(student, f.name)
                    if any(getattr(other, f.name) != ALL for other in wide)
                    else ALL
                    for f in fields(Audience)
                )
            )
            category = Counter(row[1] for row in rows).most_common(1)[0][0]
            expires_at = self._expires_at(cleaned, [row[2] for row in rows if row[2]])
            existing = conn.execute(
                "select a.id, a.is_manual from question_variants q "
                "join answers a on a.id = q.answer_id where q.scheme = %s and q.semester = %s "
                "and q.branch = %s and q.cleaned_text = %s",
                (audience.scheme, audience.semester, audience.branch, cleaned),
            ).fetchone()
            if existing is not None and existing[1]:
                return None
            if existing is not None:
                answer_id = existing[0]
                conn.execute(
                    "update answers set answer_text = %s, is_valid = true, category = %s, "
                    "expires_at = %s where id = %s",
                    (text, category, expires_at, answer_id),
                )
                conn.execute("delete from answer_sources where answer_id = %s", (answer_id,))
            else:
                answer_id = conn.execute(
                    "insert into answers (scheme, semester, branch, category, answer_text, "
                    "expires_at) values (%s, %s, %s, %s, %s, %s) returning id",
                    (
                        audience.scheme,
                        audience.semester,
                        audience.branch,
                        category,
                        text,
                        expires_at,
                    ),
                ).fetchone()[0]
                conn.execute(
                    "insert into question_variants (answer_id, scheme, semester, branch, "
                    "question_text, cleaned_text, embedding, embedding_model) "
                    "values (%s, %s, %s, %s, %s, %s, %s, %s)",
                    (
                        answer_id,
                        audience.scheme,
                        audience.semester,
                        audience.branch,
                        question,
                        cleaned,
                        vector,
                        self._parts.embedder.model_name,
                    ),
                )
            conn.execute(
                "insert into answer_sources (answer_id, chunk_id) select %s, unnest(%s::bigint[])",
                (answer_id, [hit.chunk_id for hit in cited]),
            )
            similar = conn.execute(
                "select id, scheme, semester, branch from chunks where status = 'approved' "
                "and embedding_model = %s and 1 - (embedding <=> %s) >= %s",
                (self._parts.embedder.model_name, vector, self._config.similar_question_min),
            ).fetchall()
            conn.execute(
                "insert into answer_blocks (answer_id, chunk_id) "
                "select %s, unnest(%s::bigint[]) on conflict do nothing",
                (answer_id, [row[0] for row in similar if narrower(Audience(*row[1:]), audience)]),
            )
            return answer_id

    def _expires_at(self, cleaned: str, valid_until: list[datetime]) -> datetime | None:
        ends = list(valid_until)
        if SOON.search(cleaned):
            tomorrow = self._parts.clock.now().astimezone(INDIA).date() + timedelta(days=1)
            ends.append(datetime(tomorrow.year, tomorrow.month, tomorrow.day, tzinfo=INDIA))
        return min(ends, default=None)
