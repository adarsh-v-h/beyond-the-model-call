import re
from dataclasses import dataclass
from datetime import date, datetime

import numpy as np
from psycopg import Connection

from app.asking.clean import clean
from app.audience import Audience, audience_params, fits
from app.config import Config

_WORD = re.compile(r"[a-z0-9]{3,}")


@dataclass(frozen=True)
class Hit:
    chunk_id: int
    text: str
    score: float
    audience: Audience
    title: str
    issued_on: date | None
    page_no: int | None
    sample: bool = False


@dataclass(frozen=True)
class Found:
    best_score: float | None
    hits: list[Hit]


def live(alias: str) -> str:
    return f"({alias}.valid_until is null or {alias}.valid_until > %(now)s)"


SEARCH = f"""
with visible as materialized (
    select c.id, c.text, 1 - (c.embedding <=> %(vector)s) as score,
        c.scheme, c.semester, c.branch, d.title, d.issued_on, c.page_no, d.is_sample
    from chunks c join documents d on d.id = c.document_id
    where c.status = 'approved' and c.embedding_model = %(model)s
        and {fits("c")} and {live("c")}
        and not exists (
            select 1 from chunk_overrides o join chunks n on n.id = o.new_chunk_id
            where o.old_chunk_id = c.id and n.status = 'approved'
                and {fits("n")} and {live("n")}
        )
),
by_meaning as materialized (
    select id
    from (select id, score from visible order by score desc, id limit %(top_k)s) best
    where score >= %(retrieve_min)s
),
asked as materialized (
    select word from unnest(%(words)s::text[]) word
    where ts_lexize('english_stem', word) <> '{{}}'
),
held as materialized (
    select distinct id, word
    from visible, regexp_split_to_table(lower(normalize(text, NFKC)), '[^a-z0-9]+') word
    where word <> ''
),
alike as materialized (
    select a.word as asked, h.word as held,
        case when a.word = h.word then 1 else similarity(a.word, h.word) end as likeness
    from (select distinct word from held) h
    join asked a on a.word = h.word or (
        a.word !~ '[0-9]' and h.word !~ '[0-9]'
        and similarity(a.word, h.word) >= %(word_match_min)s
    )
),
matched as (
    select h.id, a.asked, max(a.likeness) as likeness
    from held h join alike a on a.held = h.word
    group by h.id, a.asked
),
weights as (
    select asked, ln(1 + (select count(*) from visible)::float / count(*)) as weight
    from matched group by asked
),
points as materialized (
    select id, sum(likeness * weight) as points
    from matched join weights using (asked)
    group by id
),
by_words as (
    select id from points
    where exists (select from by_meaning) and id not in (select id from by_meaning)
    order by points desc, id limit %(word_k)s
),
sent as (
    select v.*, coalesce(p.points, 0) as points
    from visible v left join points p using (id)
    where v.id in (select id from by_meaning union all select id from by_words)
)
select best.score, s.id, s.text, s.score, s.scheme, s.semester, s.branch,
    s.title, s.issued_on, s.page_no, s.is_sample
from (select max(score) as score from visible) best left join sent s on true
order by
    0.5 * (s.score - min(s.score) over ())
        / greatest(max(s.score) over () - min(s.score) over (), 1e-9)
    + 0.5 * s.points / greatest(max(s.points) over (), 1e-9) desc,
    s.id
"""


def question_words(question: str) -> list[str]:
    return sorted(set(_WORD.findall(clean(question))))


def search(
    conn: Connection,
    vector: np.ndarray,
    words: list[str],
    student: Audience,
    model_name: str,
    config: Config,
    now: datetime,
) -> Found:
    rows = conn.execute(
        SEARCH,
        {
            **audience_params(student),
            "vector": vector,
            "model": model_name,
            "now": now,
            "words": words,
            "top_k": config.top_k,
            "retrieve_min": config.retrieve_min,
            "word_k": config.word_k,
            "word_match_min": config.word_match_min,
        },
    ).fetchall()
    hits = [
        Hit(row[1], row[2], float(row[3]), Audience(*row[4:7]), *row[7:11])
        for row in rows
        if row[1] is not None
    ]
    return Found(rows[0][0], hits)
