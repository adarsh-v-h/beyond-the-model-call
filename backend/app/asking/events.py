from dataclasses import dataclass
from enum import StrEnum


class Kind(StrEnum):
    TOKEN = "token"
    DONE = "done"
    FALLBACK = "fallback"


class Path(StrEnum):
    EXACT = "exact"
    NEW = "new"
    FALLBACK = "fallback"
    CLARIFY = "clarify"
    ERROR = "error"


@dataclass(frozen=True)
class Event:
    kind: str
    data: dict


@dataclass(frozen=True)
class Outcome:
    path: Path
    events: tuple[Event, ...]
    answer_id: int | None = None
    kind: str | None = None


def token(text: str) -> Event:
    return Event(Kind.TOKEN, {"text": text})


def answered(answer_id: int | None, text: str, sources: list[dict], path: Path) -> Outcome:
    done = {"answer_id": answer_id, "answer": text, "sources": sources, "path": path}
    return Outcome(path, (token(text), Event(Kind.DONE, done)), answer_id)


def fallback(kind: str, message: str, path: Path) -> Outcome:
    event = Event(Kind.FALLBACK, {"kind": kind, "message": message, "path": path})
    return Outcome(path, (event,), kind=kind)
