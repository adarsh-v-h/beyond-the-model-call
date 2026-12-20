import platform
from datetime import UTC, datetime

from app.adapters.answer_model import NvidiaAnswerModel
from app.adapters.clock import SystemClock
from app.adapters.closing_judge import TrainedClosingJudge
from app.adapters.embedder import FastEmbedEmbedder
from app.adapters.fakes import (
    FakeAnswerModel,
    FakeClock,
    FakeClosingJudge,
    FakeEmbedder,
    FakeScanReader,
    InMemoryFileStore,
)
from app.adapters.file_store import LocalFileStore
from app.adapters.paddle_reader import PaddleOcrReader
from app.adapters.pdf_reader import PdfiumReader
from app.adapters.ports import Parts, ScanReader
from app.adapters.scan_reader import RapidOcrReader
from app.asking.closing import load_examples
from app.settings import PROJECT_DIR, Settings

MODELS_DIR = PROJECT_DIR / "data" / "models"


def _scan_reader() -> ScanReader:
    if platform.system() == "Darwin" and platform.machine() == "arm64":
        return PaddleOcrReader(MODELS_DIR)
    return RapidOcrReader()


def build_parts(settings: Settings, fake: bool) -> Parts:
    if fake:
        return Parts(
            FakeClock(datetime(2026, 12, 18, 9, 0, tzinfo=UTC)),
            FakeEmbedder(),
            FakeAnswerModel([]),
            PdfiumReader(),
            FakeScanReader([]),
            InMemoryFileStore(),
            FakeClosingJudge({}),
        )
    embedder = FastEmbedEmbedder(settings.embedding_model, MODELS_DIR)
    return Parts(
        SystemClock(),
        embedder,
        NvidiaAnswerModel(
            settings.nvidia_api_key.get_secret_value(),
            settings.nvidia_base_url,
            settings.nvidia_model,
            settings.nvidia_fallback_model,
        ),
        PdfiumReader(),
        _scan_reader(),
        LocalFileStore(PROJECT_DIR / "data" / "uploads"),
        TrainedClosingJudge(
            embedder, load_examples(PROJECT_DIR / "backend" / "closing_examples.json")
        ),
    )
