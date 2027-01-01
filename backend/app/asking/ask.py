import re
from collections.abc import Iterable, Iterator
from datetime import date, datetime
from string import whitespace

from psycopg import Connection
from psycopg_pool import ConnectionPool

from app.adapters.ports import ModelCall, ModelError, Parts
from app.asking.cache import AnswerCache, CachedAnswer, load, pick, usable
from app.asking.clean import clean
from app.asking.closing import ClosingRule
from app.asking.events import Event, Outcome, Path, answered, fallback
from app.asking.flight import SingleFlight
from app.asking.prompt import (
    Reply,
    build_prompt,
    holds_blank,
    parse_reply,
    reply_schema,
    unescaped,
)
from app.asking.retrieve import Hit, live, search
from app.asking.screen import screen
from app.asking.store import Asked, Store, Trace
from app.audience import Audience, audience_params, fits, within
from app.config import INDIA, Config
from app.documents.pieces import BLANK, has_blank

NO_DOCUMENTS = fallback(
    "no_documents",
    "There are no documents for your semester yet. Ask the exam section.",
    Path.FALLBACK,
)
NOT_IN_DOCUMENTS = fallback(
    "not_found",
    "Sorry, I am not sure about this. Please ask the exam section.",
    Path.FALLBACK,
)
NOT_GIVEN = fallback(
    "not_given",
    "The document does not give this detail. Please ask the exam section.",
    Path.FALLBACK,
)
OFF_TOPIC = fallback(
    "off_topic",
    "This assistant only answers questions about college exams.",
    Path.FALLBACK,
)
CLOSING = fallback("closing", "", Path.CLARIFY)
CLOSING_UNANSWERED = fallback(
    "closing_unanswered",
    "No problem. The exam section can help with that question.",
    Path.CLARIFY,
)
NO_ANSWER_MESSAGES = frozenset(
    outcome.events[0].data["message"] for outcome in (NOT_IN_DOCUMENTS, NOT_GIVEN, NO_DOCUMENTS)
)
EXAM_SECTION = "exam section"
MISSING_DETAIL = f" Please ask the {EXAM_SECTION} for the missing detail."
VALUE_EDGES = f"{whitespace}.\"'"
BUSY = fallback("error", "The answer service is busy. Try again in a minute.", Path.ERROR)


def _sources(found: Iterable[tuple[str, date | None, int | None, bool]]) -> list[dict]:
    return [
        {
            "title": title,
            "issued_on": issued_on.isoformat() if issued_on else None,
            "page_no": page_no,
        }
        | ({"sample": True} if sample else {})
        for title, issued_on, page_no, sample in dict.fromkeys(found)
    ]


def _from_memory(answer: CachedAnswer, path: Path) -> Outcome:
    found = ((s["title"], s["issued_on"], s["page_no"], s["sample"]) for s in answer.sources)
    return answered(answer.id, answer.text, _sources(found), path)


def _copies_blank_row(row: str, sent: list[Hit]) -> bool:
    words = unescaped(row).split()
    return has_blank(" ".join(words)) and any(
        line.split() == words for hit in sent for line in hit.text.splitlines()
    )


def _blank_parts(reply: Reply, sent: list[Hit]) -> list[bool]:
    if not any(_copies_blank_row(line, sent) for line in reply.row.splitlines()):
        return []
    parts = (part.rpartition(": ")[2].strip(VALUE_EDGES) for part in reply.value.split(";"))
    return [part.lower() == BLANK for part in parts if part]


def _with_missing_detail(answer: str) -> str:
    return answer if EXAM_SECTION in answer.lower() else answer + MISSING_DETAIL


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
        words = "|".join(re.escape(word) for word in config.exam_words)
        self._exam_words = re.compile(rf"\b(?:{words})\b")
        self._closing = ClosingRule(parts.closing_judge, config)

    def ask(
        self, question: str, student: Audience, previous_reply: str | None = None
    ) -> Iterator[Event]:
        trace = Trace()
        found = self._before_model(question, student, previous_reply, trace)
        if isinstance(found, Asked):
            outcome = self._flights.run(
                (student, found.cleaned),
                lambda: self._saved_meanwhile(found),
                lambda: self._call(found, trace.calls),
            )
        else:
            outcome = found
        self._store.log(question, student, outcome, trace)
        yield from outcome.events

    def _before_model(
        self, question: str, student: Audience, previous_reply: str | None, trace: Trace
    ) -> Outcome | Asked:
        trace.closing = self._closing.decide(question, previous_reply)
        if trace.closing.closes:
            unanswered = previous_reply is not None and previous_reply.strip() in NO_ANSWER_MESSAGES
            return CLOSING_UNANSWERED if unanswered else CLOSING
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
            hits = search(conn, vector, student, embedder.model_name, self._config.top_k, now)
            trace.best_score = hits[0].score if hits else None
            sent = [hit for hit in hits if hit.score >= self._config.retrieve_min]
            has_documents = bool(sent) or self._has_documents(conn, student, now)
        asked = Asked(question, cleaned, vector, student, sent, blockers)
        if sent:
            return asked
        if has_documents:
            return self._without_answer(asked, self._names_exams(cleaned))
        if self._names_exams(cleaned):
            self._store.unanswered(asked)
        return NO_DOCUMENTS

    def _names_exams(self, cleaned: str) -> bool:
        return self._exam_words.search(cleaned) is not None

    def _without_answer(self, asked: Asked, about_exams: bool) -> Outcome:
        if not about_exams:
            return OFF_TOPIC
        self._store.unanswered(asked)
        return NOT_IN_DOCUMENTS

    def _answers(self, cleaned: str) -> list[CachedAnswer]:
        answers = self._cache.get(cleaned)
        if answers is None:
            seen = self._cache.generation()
            with self._pool.connection() as conn:
                answers = load(conn, cleaned)
            if answers:
                self._cache.put_if_current(cleaned, answers, seen)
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

    def _has_documents(self, conn: Connection, student: Audience, now: datetime) -> bool:
        row = conn.execute(
            f"select 1 from chunks c where c.status = 'approved' and {fits('c')} "
            f"and {live('c')} limit 1",
            {**audience_params(student), "now": now},
        ).fetchone()
        return row is not None

    def _saved_meanwhile(self, asked: Asked) -> Outcome | None:
        answers = self._cache.get(asked.cleaned) or []
        chosen = pick(answers, asked.student, self._parts.clock.now())
        return _from_memory(chosen, Path.NEW) if chosen else None

    def _call(self, asked: Asked, calls: list[ModelCall]) -> Outcome:
        today = self._parts.clock.now().astimezone(INDIA).date()
        system, user = build_prompt(asked.question, asked.sent, asked.student, today)
        count = len(asked.sent)
        schema = reply_schema(count, holds_blank(asked.sent))
        try:
            text = self._parts.answer_model.reply(system, user, schema, calls)
        except ModelError:
            return BUSY
        reply = parse_reply(text, count)
        if reply.kind == "bad":
            return BUSY
        blanks = _blank_parts(reply, asked.sent)
        if blanks and all(blanks):
            self._store.unanswered(asked)
            return NOT_GIVEN
        if reply.kind != "answer":
            about_exams = reply.kind == "not_in_documents" or self._names_exams(asked.cleaned)
            return self._without_answer(asked, about_exams)
        cited = sorted(
            {asked.sent[number - 1] for number in reply.sources}, key=lambda hit: hit.chunk_id
        )
        answer = _with_missing_detail(reply.answer) if any(blanks) else reply.answer
        answer_id = self._store.save(asked, cited, answer)
        sources = _sources((hit.title, hit.issued_on, hit.page_no, hit.sample) for hit in cited)
        return answered(answer_id, answer, sources, Path.NEW)
