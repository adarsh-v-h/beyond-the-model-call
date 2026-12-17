from dataclasses import dataclass
from datetime import UTC, datetime

from app.adapters.answer_model import NvidiaAnswerModel
from app.adapters.clock import SystemClock
from app.adapters.embedder import FastEmbedEmbedder
from app.adapters.fakes import FakeAnswerModel, FakeClock, FakeEmbedder
from app.adapters.ports import AnswerModel, Clock, Embedder
from app.settings import PROJECT_DIR, Settings


@dataclass(frozen=True)
class Parts:
    clock: Clock
    embedder: Embedder
    answer_model: AnswerModel


def build_parts(settings: Settings, fake: bool) -> Parts:
    if fake:
        return Parts(
            FakeClock(datetime(2026, 12, 18, 9, 0, tzinfo=UTC)),
            FakeEmbedder(),
            FakeAnswerModel([]),
        )
    return Parts(
        SystemClock(),
        FastEmbedEmbedder(settings.embedding_model, PROJECT_DIR / "data" / "models"),
        NvidiaAnswerModel(
            settings.nvidia_api_key.get_secret_value(),
            settings.nvidia_base_url,
            settings.nvidia_model,
            settings.nvidia_fallback_model,
        ),
    )
