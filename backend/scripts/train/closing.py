import hashlib
import json
import random
import re
import string
from pathlib import Path

import numpy as np

from app.adapters.closing_judge import ClosingModel
from app.adapters.embedder import FastEmbedEmbedder
from app.adapters.ports import Embedder
from app.asking.clean import clean
from app.parts import MODELS_DIR
from app.settings import Settings

EXAMPLES = Path("models/high-five/examples.json")
DOCUMENTS = Path("../data/demo/documents")
CHAT_ROWS = Path("../data/source/high-five-sgd/sets/train.jsonl")
MODEL_FILE = Path("models/high-five/weights.npz")
SEED = 2

EXAMPLE_REPEATS = 20
DOUBLE_CLOSINGS = 666
CLOSINGS_WITH_EXTRA = 2000
CHAT_CLOSINGS_WITH_EXTRA = 2000
CHAT_CLOSING_WORDS = 8
DOUBLE_GAPS = ("{} {}", "{}, {}", "{}. {}")
EXTRA_FORMS = ("{}, {}", "{} {}", "{}. {}", "{} and {}", "{} {} pls", "{}, {}")
RANDOM_LETTERS_SHARE = 0.2
SECOND_WORD_SHARE = 0.3
TYPO_SHARE = 0.4

MEMBERS = 5
HIDDEN_UNITS = 64
STEPS = 3000
INIT_SCALE = 0.05
LEARNING_RATE = 0.003
BETA_1 = 0.9
BETA_2 = 0.999
EPSILON = 1e-8
L2 = 1e-4


def load_examples(path: Path) -> list[tuple[str, bool]]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    return [(clean(row["text"]), bool(row["closing"])) for row in rows]


def load_chat_rows(path: Path) -> list[tuple[str, bool]]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    return [(clean(row["text"]), row["label"] == "none") for row in rows]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def document_words(folder: Path) -> list[str]:
    text = " ".join(path.read_text(encoding="utf-8").lower() for path in folder.glob("*.md"))
    return sorted(set(re.findall(r"[a-z]{4,}", text)))


def typo(text: str, rng: random.Random) -> str:
    if len(text) < 4:
        return text
    at = rng.randrange(1, len(text))
    kind = rng.random()
    if kind < 0.34:
        return text[:at] + text[at + 1 :]
    if kind < 0.67 and at < len(text) - 1:
        return text[:at] + text[at + 1] + text[at] + text[at + 2 :]
    return text[:at] + text[at - 1] + text[at:]


def extra_part(pool: list[str], rng: random.Random) -> str:
    if rng.random() < RANDOM_LETTERS_SHARE:
        return "".join(rng.choice(string.ascii_lowercase) for _ in range(rng.randint(2, 6)))
    extra = rng.choice(pool)
    if rng.random() < SECOND_WORD_SHARE:
        extra += " " + rng.choice(pool)
    if rng.random() < TYPO_SHARE:
        extra = typo(extra, rng)
    return extra


def extra_pool(examples: list[tuple[str, bool]], words: list[str]) -> list[str]:
    closings = [text for text, closing in examples if closing]
    closing_words = set(re.findall(r"[^\W_]+", " ".join(closings)))
    return [word for word in words if word not in closing_words]


def training_rows(
    examples: list[tuple[str, bool]], words: list[str], seed: int
) -> list[tuple[str, bool]]:
    rng = random.Random(seed)
    closings = [text for text, closing in examples if closing]
    pool = extra_pool(examples, words)
    rows = list(examples) * EXAMPLE_REPEATS
    for _ in range(DOUBLE_CLOSINGS):
        first, second = rng.sample(closings, 2)
        rows.append((rng.choice(DOUBLE_GAPS).format(first, second), True))
    for _ in range(CLOSINGS_WITH_EXTRA):
        closing = rng.choice(closings)
        extra = extra_part(pool, rng)
        rows.append((rng.choice(EXTRA_FORMS).format(closing, extra), False))
    return rows


def chat_training_rows(
    chat_rows: list[tuple[str, bool]], pool: list[str], seed: int
) -> list[tuple[str, bool]]:
    rng = random.Random(seed)
    closings = [
        text for text, closing in chat_rows if closing and len(text.split()) <= CHAT_CLOSING_WORDS
    ]
    rows = list(chat_rows)
    for _ in range(CHAT_CLOSINGS_WITH_EXTRA):
        form = rng.choice(EXTRA_FORMS)
        rows.append((form.format(rng.choice(closings), extra_part(pool, rng)), False))
    return rows


def fit_member(
    vectors: np.ndarray, labels: np.ndarray, seed: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    counts = np.bincount(labels.astype(int), minlength=2)
    row_weights = len(labels) / (2 * counts[labels.astype(int)])
    params = [
        rng.normal(0, INIT_SCALE, (vectors.shape[1], HIDDEN_UNITS)),
        np.zeros(HIDDEN_UNITS),
        rng.normal(0, INIT_SCALE, HIDDEN_UNITS),
        np.zeros(1),
    ]
    first_moments = [np.zeros_like(param) for param in params]
    second_moments = [np.zeros_like(param) for param in params]
    for step in range(1, STEPS + 1):
        hidden = np.maximum(vectors @ params[0] + params[1], 0)
        predicted = 1 / (1 + np.exp(-(hidden @ params[2] + params[3])))
        output_error = row_weights * (predicted - labels) / len(labels)
        hidden_error = np.outer(output_error, params[2]) * (hidden > 0)
        gradients = [
            vectors.T @ hidden_error + L2 * params[0],
            hidden_error.sum(axis=0),
            hidden.T @ output_error + L2 * params[2],
            np.array([output_error.sum()]),
        ]
        for index, gradient in enumerate(gradients):
            first_moments[index] = BETA_1 * first_moments[index] + (1 - BETA_1) * gradient
            second_moments[index] = BETA_2 * second_moments[index] + (1 - BETA_2) * gradient**2
            corrected_first = first_moments[index] / (1 - BETA_1**step)
            corrected_second = second_moments[index] / (1 - BETA_2**step)
            params[index] -= LEARNING_RATE * corrected_first / (np.sqrt(corrected_second) + EPSILON)
    return params[0], params[1], params[2], params[3][0]


def train(
    embedder: Embedder,
    examples: list[tuple[str, bool]],
    words: list[str],
    seed: int,
    examples_digest: str,
    chat_rows: list[tuple[str, bool]] | None = None,
) -> ClosingModel:
    cache: dict[str, np.ndarray] = {}
    members = []
    for member in range(MEMBERS):
        rows = training_rows(examples, words, seed + member)
        if chat_rows:
            rows += chat_training_rows(chat_rows, extra_pool(examples, words), seed + member)
        for text, _ in rows:
            if text not in cache:
                cache[text] = embedder.embed_query(text)
        vectors = np.array([cache[text] for text, _ in rows], dtype=np.float64)
        labels = np.array([closing for _, closing in rows], dtype=np.float64)
        members.append(fit_member(vectors, labels, seed + member))
    hidden_weights, hidden_bias, output_weights, output_bias = (
        np.stack(part) for part in zip(*members, strict=True)
    )
    return ClosingModel(
        hidden_weights=hidden_weights,
        hidden_bias=hidden_bias,
        output_weights=output_weights,
        output_bias=output_bias,
        embedding_model=embedder.model_name,
        examples_digest=examples_digest,
    )


def main() -> None:
    examples = load_examples(EXAMPLES)
    chat_rows = load_chat_rows(CHAT_ROWS)
    embedder = FastEmbedEmbedder(Settings().embedding_model, MODELS_DIR)
    model = train(
        embedder,
        examples,
        document_words(DOCUMENTS),
        seed=SEED,
        examples_digest=digest(EXAMPLES),
        chat_rows=chat_rows,
    )
    model.save(MODEL_FILE)
    made_up = DOUBLE_CLOSINGS + CLOSINGS_WITH_EXTRA + CHAT_CLOSINGS_WITH_EXTRA
    print(
        f"examples: {len(examples)}, chat rows: {len(chat_rows)}, "
        f"made-up rows per member: {made_up}, members: {MEMBERS}"
    )


if __name__ == "__main__":
    main()
