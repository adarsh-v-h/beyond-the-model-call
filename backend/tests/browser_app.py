from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace

from fastapi import FastAPI

from app.adapters.fakes import FakeAnswerModel
from app.config import load_config
from app.documents.categories import fill_sample_vectors
from app.main import create_app
from app.parts import build_parts
from app.settings import Settings
from tests.database import fresh_database
from tests.replies import found

REPLY = found("The late fee is Rs 500.", 1)


def build() -> FastAPI:
    settings = Settings()
    pool, _ = fresh_database(settings)
    parts = replace(build_parts(settings, fake=True), answer_model=FakeAnswerModel([REPLY] * 4))
    with pool.connection() as conn:
        fill_sample_vectors(conn, parts.embedder)
        conn.commit()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        pool.close()

    return create_app(parts, pool, load_config(), lifespan)
