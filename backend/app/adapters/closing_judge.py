import hashlib
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Self

import numpy as np

from app.adapters.ports import Embedder

ARRAY_FIELDS = ("hidden_weights", "hidden_bias", "output_weights", "output_bias")


@dataclass(frozen=True)
class ClosingModel:
    hidden_weights: np.ndarray
    hidden_bias: np.ndarray
    output_weights: np.ndarray
    output_bias: np.ndarray
    embedding_model: str
    examples_digest: str
    version: str = "unsaved"

    def member_scores(self, vectors: np.ndarray) -> np.ndarray:
        hidden = np.einsum("ri,mih->mrh", vectors, self.hidden_weights)
        hidden = np.maximum(hidden + self.hidden_bias[:, None, :], 0)
        logits = np.einsum("mrh,mh->mr", hidden, self.output_weights)
        logits = logits + self.output_bias[:, None]
        return 1 / (1 + np.exp(-logits))

    def scores(self, vectors: np.ndarray) -> np.ndarray:
        return self.member_scores(vectors).min(axis=0)

    def save(self, path: Path) -> None:
        with path.open("wb") as file:
            np.savez(
                file,
                **{name: getattr(self, name).astype(np.float32) for name in ARRAY_FIELDS},
                embedding_model=np.array(self.embedding_model),
                examples_digest=np.array(self.examples_digest),
            )

    @classmethod
    def load(cls, path: Path) -> Self:
        content = path.read_bytes()
        with np.load(BytesIO(content), allow_pickle=False) as stored:
            return cls(
                **{name: stored[name] for name in ARRAY_FIELDS},
                embedding_model=str(stored["embedding_model"]),
                examples_digest=str(stored["examples_digest"]),
                version=hashlib.sha256(content).hexdigest()[:12],
            )


class StoredClosingJudge:
    def __init__(self, embedder: Embedder, model: ClosingModel) -> None:
        if model.embedding_model != embedder.model_name:
            raise ValueError(
                f"closing model was trained for {model.embedding_model}, "
                f"but the embedder is {embedder.model_name}"
            )
        self._embedder = embedder
        self._model = model
        self.version = model.version

    def score(self, text: str) -> float:
        return min(self.member_scores(text))

    def member_scores(self, text: str) -> tuple[float, ...]:
        vector = self._embedder.embed_query(text)
        return tuple(self._model.member_scores(vector[None, :])[:, 0].tolist())
