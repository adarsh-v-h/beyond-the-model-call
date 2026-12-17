from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field

from app.audience import Audience

router = APIRouter()


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    scheme: str
    semester: int
    branch: str


def _checked(request: Request, body: Question) -> tuple[str, Audience]:
    config = request.app.state.config
    if body.scheme not in config.schemes:
        raise HTTPException(422, "unknown scheme")
    if body.semester not in config.semesters:
        raise HTTPException(422, "unknown semester")
    with request.app.state.pool.connection() as conn:
        known = conn.execute("select 1 from branches where code = %s", (body.branch,)).fetchone()
    if known is None:
        raise HTTPException(422, "unknown branch")
    return body.question, Audience(body.scheme, str(body.semester), body.branch)


@router.post("/api/ask", response_class=EventSourceResponse)
def ask(
    request: Request, checked: Annotated[tuple[str, Audience], Depends(_checked)]
) -> Iterator[ServerSentEvent]:
    for event in request.app.state.asker.ask(*checked):
        yield ServerSentEvent(event=event.kind, data=event.data)
