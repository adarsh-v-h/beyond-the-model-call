from dataclasses import dataclass, fields

ALL = "all"


@dataclass(frozen=True)
class Audience:
    scheme: str
    semester: str
    branch: str


def within(a: Audience, b: Audience) -> bool:
    return all(getattr(b, f.name) in (ALL, getattr(a, f.name)) for f in fields(Audience))


def narrower(a: Audience, b: Audience) -> bool:
    return within(a, b) and a != b


def narrowness(a: Audience) -> int:
    return sum(getattr(a, f.name) != ALL for f in fields(Audience))
