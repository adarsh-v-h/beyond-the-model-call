import hashlib
import re
from datetime import datetime, timedelta

import numpy as np

from app.adapters.ports import EMBEDDING_DIM, Block, ModelCall, check_key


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

    def count_tokens(self, text: str) -> int:
        return len(text.split())


class FakeAnswerModel:
    def __init__(self, replies: list[str | Exception]) -> None:
        self._replies = list(replies)
        self.calls: list[dict] = []

    def reply(self, system: str, user: str, schema: dict, calls: list[ModelCall]) -> str:
        self.calls.append({"system": system, "user": user, "schema": schema})
        if not self._replies:
            raise AssertionError("no fake reply left")
        reply = self._replies.pop(0)
        if isinstance(reply, Exception):
            calls.append(ModelCall("fake", None, 0, type(reply).__name__))
            raise reply
        calls.append(ModelCall("fake", 0, 0, None))
        return reply


class FakeScanReader:
    def __init__(self, pages: list[list[Block]]) -> None:
        self._pages = list(pages)
        self._always_empty = not pages

    def read(self, image: np.ndarray) -> list[Block]:
        if self._always_empty:
            return []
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


class FakeClosingJudge:
    version = "fake"

    def __init__(self, scores: dict[str, float | tuple[float, ...]]) -> None:
        self._scores = scores

    def score(self, text: str) -> float:
        return min(self.member_scores(text))

    def member_scores(self, text: str) -> tuple[float, ...]:
        scores = self._scores.get(text, 0.0)
        return scores if isinstance(scores, tuple) else (scores,) * 5
