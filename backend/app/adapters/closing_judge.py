import numpy as np

from app.adapters.ports import Embedder

PENALTY_C = 10.0
MAX_STEPS = 100
STEP_TOLERANCE = 1e-10


def _fit(features: np.ndarray, labels: np.ndarray) -> np.ndarray:
    rows = np.hstack([features, np.ones((len(features), 1))])
    counts = np.bincount(labels.astype(int), minlength=2)
    weights = PENALTY_C * len(labels) / (2 * counts[labels.astype(int)])
    penalty = np.ones(rows.shape[1])
    penalty[-1] = 0.0
    coef = np.zeros(rows.shape[1])
    for _ in range(MAX_STEPS):
        prob = 1 / (1 + np.exp(-rows @ coef))
        gradient = penalty * coef + rows.T @ (weights * (prob - labels))
        hessian = np.diag(penalty) + (rows.T * (weights * prob * (1 - prob))) @ rows
        step = np.linalg.solve(hessian, gradient)
        coef -= step
        if np.max(np.abs(step)) < STEP_TOLERANCE:
            break
    return coef


class TrainedClosingJudge:
    def __init__(self, embedder: Embedder, examples: list[tuple[str, bool]]) -> None:
        self._embedder = embedder
        self._examples = examples
        self._coef: np.ndarray | None = None

    def _trained(self) -> np.ndarray:
        if self._coef is None:
            features = np.array(
                [self._embedder.embed_query(text) for text, _ in self._examples], dtype=float
            )
            labels = np.array([closing for _, closing in self._examples], dtype=float)
            self._coef = _fit(features, labels)
        return self._coef

    def score(self, text: str) -> float:
        coef = self._trained()
        logit = float(self._embedder.embed_query(text) @ coef[:-1] + coef[-1])
        return float(1 / (1 + np.exp(-logit)))
