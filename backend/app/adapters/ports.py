from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

import numpy as np

EMBEDDING_DIM = 384


class ModelError(Exception):
    pass


class Clock(Protocol):
    def now(self) -> datetime: ...


class Embedder(Protocol):
    dim: int
    model_name: str

    def embed_query(self, text: str) -> np.ndarray: ...

    def embed_passages(self, texts: list[str]) -> list[np.ndarray]: ...


class AnswerModel(Protocol):
    def stream(self, system: str, user: str, calls: list[str]) -> Iterator[str]: ...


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


class PdfReader(Protocol):
    def pages(self, data: bytes) -> list[Page]: ...


class ScanReader(Protocol):
    def read(self, image: np.ndarray) -> list[TextBox]: ...


class FileStore(Protocol):
    def save(self, key: str, data: bytes) -> None: ...

    def load(self, key: str) -> bytes: ...
