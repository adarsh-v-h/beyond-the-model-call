from collections.abc import AsyncIterator
from typing import Annotated

from anyio import CapacityLimiter, to_thread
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
async def ask(
    request: Request, checked: Annotated[tuple[str, Audience], Depends(_checked)]
) -> AsyncIterator[ServerSentEvent]:
    async with request.app.state.ask_slots:
        events = request.app.state.asker.ask(*checked)
        own_thread = CapacityLimiter(1)
        while event := await to_thread.run_sync(next, events, None, limiter=own_thread):
            yield ServerSentEvent(event=event.kind, data=event.data)
