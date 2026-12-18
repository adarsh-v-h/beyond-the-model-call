from collections.abc import Iterator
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
