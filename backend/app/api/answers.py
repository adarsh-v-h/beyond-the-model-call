from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app import event_log

router = APIRouter()


class Report(BaseModel):
    session_id: str = Field(min_length=8, max_length=64)


@router.post("/api/answers/{answer_id}/report")
def report(request: Request, answer_id: int, body: Report) -> dict:
    limit = request.app.state.config.report_limit
    with request.app.state.pool.connection() as conn:
        if conn.execute("select 1 from answers where id = %s", (answer_id,)).fetchone() is None:
            raise HTTPException(404, "answer not found")
        is_new = conn.execute(
            "insert into answer_reports (answer_id, session_id) select %s, %s "
            "where exists (select 1 from answers where id = %s and is_valid) "
            "on conflict do nothing",
            (answer_id, body.session_id, answer_id),
        ).rowcount
        reports = conn.execute(
            "select count(*) from answer_reports where answer_id = %s", (answer_id,)
        ).fetchone()[0]
        if reports >= limit:
            conn.execute("update answers set is_valid = false where id = %s", (answer_id,))
        if is_new:
            event_log.write(
                conn, "answer.report", "student", "answer", answer_id, {"reports": reports}
            )
        conn.commit()
    if reports >= limit:
        request.app.state.cache.forget([answer_id])
    return {"reports": reports}
