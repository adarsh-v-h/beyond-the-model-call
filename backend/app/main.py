from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from anyio import Semaphore
from fastapi import FastAPI
from psycopg_pool import ConnectionPool
from starlette.types import Lifespan

from app.api import admin, answers, ask, health, options
from app.asking.ask import Asker
from app.asking.cache import AnswerCache
from app.config import Config, load_config
from app.db import migrate, open_pool
from app.documents.categories import fill_sample_vectors
from app.parts import Parts, build_parts
from app.settings import Settings


def create_app(
    parts: Parts,
    pool: ConnectionPool,
    config: Config,
    lifespan: Lifespan[FastAPI] | None = None,
) -> FastAPI:
    app = FastAPI(lifespan=lifespan)
    app.state.parts = parts
    app.state.pool = pool
    app.state.config = config
    app.state.cache = AnswerCache(config.cache_size)
    app.state.asker = Asker(pool, parts, config, app.state.cache)
    app.state.ask_slots = Semaphore(config.ask_slots)
    app.include_router(health.router)
    app.include_router(options.router)
    app.include_router(admin.router)
    app.include_router(ask.router)
    app.include_router(answers.router)
    return app


def build() -> FastAPI:
    settings = Settings()
    pool = open_pool(settings, settings.db_name)
    parts = build_parts(settings, fake=False)
    with pool.connection() as conn:
        migrate(conn)
        fill_sample_vectors(conn, parts.embedder)
        conn.commit()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        pool.close()

    return create_app(parts, pool, load_config(), lifespan)
