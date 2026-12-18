import hashlib
import re
from collections.abc import Iterator
from datetime import datetime, timedelta

import numpy as np

from app.adapters.file_store import check_key
from app.adapters.ports import EMBEDDING_DIM, TextBox


class FakeClock:
    def __init__(self, start: datetime) -> None:
        self._now = start

    def now(self) -> datetime:
        return self._now

    def advance(self, delta: timedelta) -> None:
        self._now += delta


class FakeEmbedder:
    dim = EMBEDDING_DIM
    model_name = "fake-embedder"

    def _embed(self, text: str) -> np.ndarray:
        vector = np.zeros(self.dim, dtype=np.float32)
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            vector[int(hashlib.sha256(word.encode()).hexdigest()[:8], 16) % self.dim] += 1
        norm = np.linalg.norm(vector)
        return vector / norm if norm else vector

    def embed_query(self, text: str) -> np.ndarray:
        return self._embed(text)

    def embed_passages(self, texts: list[str]) -> list[np.ndarray]:
        return [self._embed(text) for text in texts]


class FakeAnswerModel:
    def __init__(self, replies: list[str | Exception]) -> None:
        self._replies = list(replies)
        self.calls: list[dict[str, str]] = []

    def stream(self, system: str, user: str, calls: list[str]) -> Iterator[str]:
        calls.append("fake")
        self.calls.append({"system": system, "user": user})
        if not self._replies:
            raise AssertionError("no fake reply left")
        reply = self._replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        for start in range(0, len(reply), 8):
            yield reply[start : start + 8]


class FakeScanReader:
    def __init__(self, pages: list[list[TextBox]]) -> None:
        self._pages = list(pages)

    def read(self, image: np.ndarray) -> list[TextBox]:
        if not self._pages:
            raise AssertionError("no fake scan page left")
        return self._pages.pop(0)


class InMemoryFileStore:
    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    def save(self, key: str, data: bytes) -> None:
        self.files[check_key(key)] = data

    def load(self, key: str) -> bytes:
        return self.files[check_key(key)]
