from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Literal, Protocol

import numpy as np

EMBEDDING_DIM = 384

BlockKind = Literal["heading", "text", "caption", "table", "chart", "image"]


class ModelError(Exception):
    pass


class UnsupportedFile(ValueError):
    pass


def check_key(key: str) -> str:
    if key.startswith("/") or ".." in Path(key).parts:
        raise ValueError("bad file key")
    return key


class Clock(Protocol):
    def now(self) -> datetime: ...


class Embedder(Protocol):
    dim: int
    model_name: str

    def embed_query(self, text: str) -> np.ndarray: ...

    def embed_passages(self, texts: list[str]) -> list[np.ndarray]: ...

    def count_tokens(self, text: str) -> int: ...


@dataclass(frozen=True)
class ModelCall:
    model: str
    first_word_ms: int | None
    total_ms: int
    error: str | None


class AnswerModel(Protocol):
    def reply(self, system: str, user: str, schema: dict, calls: list[ModelCall]) -> str: ...


@dataclass(frozen=True)
class Page:
    number: int
    text: str
    image: np.ndarray


@dataclass(frozen=True)
class TextBox:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float


@dataclass(frozen=True)
class Block:
    kind: BlockKind
    text: str
    rows: list[list[str]] = field(default_factory=list)
    header_rows: int = 0


class PdfReader(Protocol):
    def pages(self, data: bytes) -> list[Page]: ...


class ScanReader(Protocol):
    def read(self, image: np.ndarray) -> list[Block]: ...


class ClosingJudge(Protocol):
    version: str

    def score(self, text: str) -> float: ...

    def member_scores(self, text: str) -> tuple[float, ...]: ...


class FileStore(Protocol):
    def save(self, key: str, data: bytes) -> None: ...

    def load(self, key: str) -> bytes: ...


@dataclass(frozen=True)
class Parts:
    clock: Clock
    embedder: Embedder
    answer_model: AnswerModel
    pdf_reader: PdfReader
    scan_reader: ScanReader
    file_store: FileStore
    closing_judge: ClosingJudge
