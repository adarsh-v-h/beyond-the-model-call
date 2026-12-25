from pathlib import Path

import numpy as np
from fastembed import TextEmbedding

from app.adapters.ports import EMBEDDING_DIM

QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class FastEmbedEmbedder:
    dim = EMBEDDING_DIM

    def __init__(self, model_name: str, cache_dir: Path) -> None:
        self.model_name = model_name
        self._cache_dir = cache_dir
        self._model: TextEmbedding | None = None

    def _loaded(self) -> TextEmbedding:
        if self._model is None:
            self._model = TextEmbedding(self.model_name, cache_dir=str(self._cache_dir))
        return self._model

    def _embed(self, texts: list[str]) -> list[np.ndarray]:
        vectors = []
        for vector in self._loaded().embed(texts):
            vector = np.asarray(vector, dtype=np.float32)
            norm = np.linalg.norm(vector)
            vectors.append(vector / norm if norm else vector)
        return vectors

    def embed_query(self, text: str) -> np.ndarray:
        return self._embed([QUERY_PREFIX + text])[0]

    def embed_passages(self, texts: list[str]) -> list[np.ndarray]:
        return self._embed(texts)

    def count_tokens(self, text: str) -> int:
        return self._loaded().token_count(text)
