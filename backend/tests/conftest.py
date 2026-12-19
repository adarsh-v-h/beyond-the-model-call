import pytest
from fastapi.testclient import TestClient

from app.config import load_config
from app.main import create_app
from app.parts import build_parts
from app.settings import Settings
from tests.database import fresh_database


@pytest.fixture(scope="session")
def settings():
    return Settings()


@pytest.fixture(scope="session")
def pool_and_applied(settings):
    pool, applied = fresh_database(settings)
    yield pool, applied
    pool.close()


@pytest.fixture(scope="session")
def pool(pool_and_applied):
    return pool_and_applied[0]


@pytest.fixture
def conn(pool):
    with pool.connection() as c, c.transaction(force_rollback=True):
        yield c


@pytest.fixture
def client(settings, pool):
    app = create_app(parts=build_parts(settings, fake=True), pool=pool, config=load_config())
    with TestClient(app) as c:
        yield c
