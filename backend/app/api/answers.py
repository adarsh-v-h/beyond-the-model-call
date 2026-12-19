from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

router = APIRouter()


class Report(BaseModel):
    session_id: str = Field(min_length=8, max_length=64)


@router.post("/api/answers/{answer_id}/report")
def report(request: Request, answer_id: int, body: Report) -> dict:
    limit = request.app.state.config.report_limit
    with request.app.state.pool.connection() as conn:
        if conn.execute("select 1 from answers where id = %s", (answer_id,)).fetchone() is None:
            raise HTTPException(404, "answer not found")
        conn.execute(
            "insert into answer_reports (answer_id, session_id) values (%s, %s) "
            "on conflict do nothing",
            (answer_id, body.session_id),
        )
        reports = conn.execute(
            "select count(*) from answer_reports where answer_id = %s", (answer_id,)
        ).fetchone()[0]
        if reports >= limit:
            conn.execute("update answers set is_valid = false where id = %s", (answer_id,))
        conn.commit()
    if reports >= limit:
        request.app.state.cache.forget([answer_id])
    return {"reports": reports}
