from fastapi import HTTPException, Request

from app.audience import ALL


def _branch_exists(request: Request, branch: str) -> bool:
    with request.app.state.pool.connection() as conn:
        row = conn.execute("select 1 from branches where code = %s", (branch,)).fetchone()
    return row is not None


def check_audience(
    request: Request,
    scheme: str | None,
    semester: str | None,
    branch: str | None,
    allow_all: bool,
) -> None:
    config = request.app.state.config
    accepted = (None, ALL) if allow_all else (None,)
    if scheme not in (*accepted, *config.schemes):
        raise HTTPException(422, "unknown scheme")
    if semester not in (*accepted, *map(str, config.semesters)):
        raise HTTPException(422, "unknown semester")
    if branch not in accepted and not _branch_exists(request, branch):
        raise HTTPException(422, "unknown branch")
