from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from psycopg_pool import ConnectionPool

from app.api import health, options
from app.config import Config, load_config
from app.db import migrate, open_pool
from app.parts import Parts, build_parts
from app.settings import Settings


def create_app(parts: Parts, pool: ConnectionPool, config: Config) -> FastAPI:
    app = FastAPI()
    app.state.parts = parts
    app.state.pool = pool
    app.state.config = config
    app.include_router(health.router)
    app.include_router(options.router)
    return app


def build() -> FastAPI:
    settings = Settings()
    pool = open_pool(settings, settings.db_name)
    with pool.connection() as conn:
        migrate(conn)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        pool.close()

    app = create_app(build_parts(settings, fake=False), pool, load_config())
    app.router.lifespan_context = lifespan
    origins = [f"http://{host}:{settings.frontend_port}" for host in ("127.0.0.1", "localhost")]
    app.add_middleware(CORSMiddleware, allow_origins=origins)
    return app
