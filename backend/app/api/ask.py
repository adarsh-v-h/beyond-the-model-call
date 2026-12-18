from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field

from app.api.audience import check_audience
from app.audience import Audience

MAX_REQUEST_LENGTH = 2000

router = APIRouter()


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_REQUEST_LENGTH)
    scheme: str
    semester: int
    branch: str


def _checked(request: Request, body: Question) -> tuple[str, Audience]:
    student = Audience(body.scheme, str(body.semester), body.branch)
    check_audience(request, student.scheme, student.semester, student.branch, allow_all=False)
    return body.question, student


@router.post("/api/ask", response_class=EventSourceResponse)
def ask(
    request: Request, checked: Annotated[tuple[str, Audience], Depends(_checked)]
) -> Iterator[ServerSentEvent]:
    for event in request.app.state.asker.ask(*checked):
        yield ServerSentEvent(event=event.kind, data=event.data)
