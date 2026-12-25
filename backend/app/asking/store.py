import logging
import re
import time
from collections import Counter
from dataclasses import asdict, astuple, dataclass, field, fields
from datetime import datetime, timedelta

import numpy as np
from psycopg import Connection
from psycopg_pool import ConnectionPool

from app import event_log
from app.adapters.ports import ModelCall, Parts
from app.asking.cache import AnswerCache, CachedAnswer, load
from app.asking.closing import ClosingDecision, closing_log_data
from app.asking.events import Outcome
from app.asking.retrieve import Hit
from app.audience import ALL, Audience, audience_params, narrower
from app.config import INDIA, Config
from app.documents.categories import suggest_category

logger = logging.getLogger(__name__)

SOON = re.compile(r"\b(today|tomorrow|tonight|next|upcoming|this week)\b")


@dataclass(frozen=True)
class Asked:
    question: str
    cleaned: str
    vector: np.ndarray
    student: Audience
    sent: list[Hit]
    blockers: list[Audience]


@dataclass
class Trace:
    started: float = field(default_factory=time.monotonic)
    best_score: float | None = None
    calls: list[ModelCall] = field(default_factory=list)
    closing: ClosingDecision | None = None


def _answer_audience(asked: Asked) -> Audience:
    used = [hit.audience for hit in asked.sent] + asked.blockers
    return Audience(
        *(
            getattr(asked.student, f.name)
            if any(getattr(audience, f.name) != ALL for audience in used)
            else ALL
            for f in fields(Audience)
        )
    )


class Store:
    def __init__(
        self, pool: ConnectionPool, parts: Parts, config: Config, cache: AnswerCache
    ) -> None:
        self._pool = pool
        self._parts = parts
        self._config = config
        self._cache = cache

    def log(self, question: str, student: Audience, outcome: Outcome, trace: Trace) -> None:
        with self._pool.connection() as conn:
            log_id = conn.execute(
                "insert into query_log (question_text, scheme, semester, branch, path, "
                "kind, model_calls, best_score, answer_id, ms) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) returning id",
                (
                    question,
                    student.scheme,
                    student.semester,
                    student.branch,
                    outcome.path,
                    outcome.kind,
                    len(trace.calls),
                    trace.best_score,
                    outcome.answer_id,
                    round((time.monotonic() - trace.started) * 1000),
                ),
            ).fetchone()[0]
            for call in trace.calls:
                event_log.write(
                    conn,
                    "model.call",
                    "system",
                    "question",
                    log_id,
                    asdict(call),
                    "failure" if call.error else "success",
                )
            if trace.closing is not None:
                self._log_closing(conn, log_id, question, trace.closing)
            conn.commit()

    def _log_closing(
        self, conn: Connection, log_id: int, question: str, decision: ClosingDecision
    ) -> None:
        try:
            data = closing_log_data(
                question,
                decision,
                self._config.closing_min,
                self._parts.closing_judge.version,
            )
            with conn.transaction():
                event_log.write(conn, "closing.decision", "system", "question", log_id, data)
        except Exception:
            logger.warning("closing decision of question %s not logged", log_id, exc_info=True)

    def hit(self, answer: CachedAnswer) -> None:
        answer.hit_count += 1
        with self._pool.connection() as conn:
            conn.execute("update answers set hit_count = hit_count + 1 where id = %s", (answer.id,))
            conn.commit()

    def unanswered(self, asked: Asked) -> None:
        with self._pool.connection() as conn:
            conn.execute(
                "insert into unanswered (question_text, cleaned_text, scheme, semester, branch, "
                "category, embedding, embedding_model) values (%(question)s, %(cleaned)s, "
                "%(scheme)s, %(semester)s, %(branch)s, %(category)s, %(vector)s, %(model)s) "
                "on conflict (cleaned_text, scheme, semester, branch) "
                "do update set asked_count = unanswered.asked_count + 1, "
                "embedding = excluded.embedding, embedding_model = excluded.embedding_model",
                {
                    **audience_params(asked.student),
                    "question": asked.question,
                    "cleaned": asked.cleaned,
                    "category": suggest_category(conn, asked.vector),
                    "vector": asked.vector,
                    "model": self._parts.embedder.model_name,
                },
            )
            conn.commit()

    def save(self, asked: Asked, cited: list[Hit], text: str) -> int | None:
        with self._pool.connection() as conn:
            with conn.transaction():
                answer_id = self._write(conn, asked, cited, text)
            if answer_id is not None:
                seen = self._cache.generation()
                answers = load(conn, asked.cleaned)
                self._cache.put_if_current(asked.cleaned, answers, seen)
                conn.commit()
        return answer_id

    def _write(self, conn: Connection, asked: Asked, cited: list[Hit], text: str) -> int | None:
        cited_ids = [hit.chunk_id for hit in cited]
        rows = conn.execute(
            "select status, category, valid_until from chunks where id = any(%s) "
            "order by id for share",
            (cited_ids,),
        ).fetchall()
        if len(rows) < len(cited) or any(row[0] != "approved" for row in rows):
            return None
        audience = _answer_audience(asked)
        category = Counter(row[1] for row in rows).most_common(1)[0][0]
        expires_at = self._expires_at(asked.cleaned, [row[2] for row in rows if row[2]])
        conn.execute(
            "select pg_advisory_xact_lock(hashtextextended(%s, 0))",
            ("|".join((*astuple(audience), asked.cleaned)),),
        )
        existing = conn.execute(
            "select a.id, a.is_manual from question_variants q "
            "join answers a on a.id = q.answer_id where q.scheme = %s and q.semester = %s "
            "and q.branch = %s and q.cleaned_text = %s",
            (audience.scheme, audience.semester, audience.branch, asked.cleaned),
        ).fetchone()
        if existing is None:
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
            self._add_variant(conn, answer_id, audience, asked)
        else:
            answer_id, is_manual = existing
            if is_manual:
                return None
            conn.execute(
                "update answers set answer_text = %s, is_valid = true, category = %s, "
                "expires_at = %s where id = %s",
                (text, category, expires_at, answer_id),
            )
            conn.execute("delete from answer_sources where answer_id = %s", (answer_id,))
            conn.execute("delete from answer_reports where answer_id = %s", (answer_id,))
        conn.execute(
            "insert into answer_sources (answer_id, chunk_id) select %s, unnest(%s::bigint[])",
            (answer_id, cited_ids),
        )
        self._block_narrower(conn, answer_id, audience, asked.vector)
        return answer_id

    def _add_variant(
        self, conn: Connection, answer_id: int, audience: Audience, asked: Asked
    ) -> None:
        conn.execute(
            "insert into question_variants (answer_id, scheme, semester, branch, "
            "question_text, cleaned_text, embedding, embedding_model) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s)",
            (
                answer_id,
                audience.scheme,
                audience.semester,
                audience.branch,
                asked.question,
                asked.cleaned,
                asked.vector,
                self._parts.embedder.model_name,
            ),
        )

    def _block_narrower(
        self, conn: Connection, answer_id: int, audience: Audience, vector: np.ndarray
    ) -> None:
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

    def _expires_at(self, cleaned: str, valid_until: list[datetime]) -> datetime | None:
        ends = list(valid_until)
        if SOON.search(cleaned):
            tomorrow = self._parts.clock.now().astimezone(INDIA).date() + timedelta(days=1)
            ends.append(datetime(tomorrow.year, tomorrow.month, tomorrow.day, tzinfo=INDIA))
        return min(ends, default=None)
