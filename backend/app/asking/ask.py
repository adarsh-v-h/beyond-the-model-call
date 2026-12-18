from collections.abc import Generator, Iterator
from datetime import date

from psycopg import Connection
from psycopg_pool import ConnectionPool

from app.adapters.ports import ModelError, Parts
from app.asking.cache import AnswerCache, CachedAnswer, load, pick, usable
from app.asking.clean import clean
from app.asking.events import Event, Outcome, Path, answered, fallback, token
from app.asking.flight import SingleFlight
from app.asking.prompt import NOT_FOUND, build_prompt, parse_reply
from app.asking.retrieve import audience_params, fits, search
from app.asking.screen import screen
from app.asking.store import Asked, Store, Trace
from app.audience import Audience, within
from app.config import INDIA, Config

HOLD_CHARACTERS = 12
NO_DOCUMENTS = fallback(
    "no_documents",
    "There are no documents for your semester yet. Please ask the exam section.",
    Path.FALLBACK,
)
NOT_IN_DOCUMENTS = fallback(
    "not_found",
    "I could not find this in the exam documents. Please ask the exam section.",
    Path.FALLBACK,
)
BUSY = fallback("error", "The answer service is busy. Please try again in a minute.", Path.ERROR)


def _source(title: str, issued_on: date | None, page_no: int | None) -> dict:
    return {
        "title": title,
        "issued_on": issued_on.isoformat() if issued_on else None,
        "page_no": page_no,
    }


def _from_memory(answer: CachedAnswer, path: Path) -> Outcome:
    return answered(answer.id, answer.text, [_source(**source) for source in answer.sources], path)


def _ready(text: str) -> bool:
    head = text.strip()
    return (
        len(text) >= HOLD_CHARACTERS
        and not head.startswith(NOT_FOUND)
        and not NOT_FOUND.startswith(head)
    )


class Asker:
    def __init__(
        self, pool: ConnectionPool, parts: Parts, config: Config, cache: AnswerCache
    ) -> None:
        self._pool = pool
        self._parts = parts
        self._config = config
        self._cache = cache
        self._store = Store(pool, parts, config, cache)
        self._flights = SingleFlight(config.flight_wait_seconds, BUSY)

    def ask(self, question: str, student: Audience) -> Iterator[Event]:
        trace = Trace()
        found = self._before_model(question, student, trace)
        if isinstance(found, Asked):
            outcome = yield from self._flights.run(
                (student, found.cleaned),
                lambda: self._saved_meanwhile(found),
                lambda: self._call(found, trace.calls),
            )
        else:
            outcome = found
            yield from outcome.events
        self._store.log(question, student, outcome, trace)

    def _before_model(self, question: str, student: Audience, trace: Trace) -> Outcome | Asked:
        screened = screen(question, int(student.semester))
        if screened is not None:
            return fallback(screened.kind, screened.message, Path.CLARIFY)
        cleaned = clean(question)
        now = self._parts.clock.now()
        answers = self._answers(cleaned)
        chosen = pick(answers, student, now)
        if chosen is not None:
            self._store.hit(chosen)
            return _from_memory(chosen, Path.EXACT)
        blockers = [
            block
            for answer in answers
            if usable(answer, student, now)
            for block in answer.blocks
            if within(student, block)
        ]
        embedder = self._parts.embedder
        with self._pool.connection() as conn:
            if self._reported(conn, cleaned, student):
                return NOT_IN_DOCUMENTS
            vector = embedder.embed_query(question)
            hits = search(conn, vector, student, embedder.model_name, self._config.top_k)
            trace.best_score = hits[0].score if hits else None
            sent = [hit for hit in hits if hit.score >= self._config.retrieve_min]
            has_documents = bool(sent) or self._has_documents(conn, student)
        if not sent:
            self._store.unanswered(question, student)
            return NOT_IN_DOCUMENTS if has_documents else NO_DOCUMENTS
        return Asked(question, cleaned, vector, student, sent, blockers)

    def _answers(self, cleaned: str) -> list[CachedAnswer]:
        answers = self._cache.get(cleaned)
        if answers is None:
            with self._pool.connection() as conn:
                answers = load(conn, cleaned)
            if answers:
                self._cache.put(cleaned, answers)
        return answers

    def _reported(self, conn: Connection, cleaned: str, student: Audience) -> bool:
        row = conn.execute(
            f"select 1 from question_variants q where q.cleaned_text = %(cleaned)s "
            f"and {fits('q')} and (select count(*) from answer_reports r "
            "where r.answer_id = q.answer_id) >= %(limit)s limit 1",
            {
                **audience_params(student),
                "cleaned": cleaned,
                "limit": self._config.report_limit,
            },
        ).fetchone()
        return row is not None

    def _has_documents(self, conn: Connection, student: Audience) -> bool:
        row = conn.execute(
            f"select 1 from chunks c where c.status = 'approved' and {fits('c')} limit 1",
            audience_params(student),
        ).fetchone()
        return row is not None

    def _saved_meanwhile(self, asked: Asked) -> Outcome | None:
        answers = self._cache.get(asked.cleaned) or []
        chosen = pick(answers, asked.student, self._parts.clock.now())
        return _from_memory(chosen, Path.NEW) if chosen else None

    def _call(self, asked: Asked, calls: list[str]) -> Generator[Event, None, Outcome]:
        today = self._parts.clock.now().astimezone(INDIA).date()
        system, user = build_prompt(asked.question, asked.sent, asked.student, today)
        text = ""
        streaming = False
        try:
            for piece in self._parts.answer_model.stream(system, user, calls):
                text += piece
                if streaming:
                    yield token(piece)
                elif _ready(text):
                    streaming = True
                    yield token(text)
        except ModelError:
            return BUSY
        reply = parse_reply(text, len(asked.sent))
        if reply.kind == "not_found":
            self._store.unanswered(asked.question, asked.student)
            return NOT_IN_DOCUMENTS
        if reply.kind == "bad":
            return answered(None, reply.answer, [], Path.NEW)
        cited = sorted(
            {asked.sent[number - 1] for number in reply.sources}, key=lambda hit: hit.chunk_id
        )
        answer_id = self._store.save(asked, cited, reply.answer)
        sources = [_source(hit.title, hit.issued_on, hit.page_no) for hit in cited]
        return answered(answer_id, reply.answer, sources, Path.NEW)
