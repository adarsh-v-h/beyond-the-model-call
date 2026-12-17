import pytest
from fastapi.testclient import TestClient

from app.config import load_config
from app.db import migrate, open_pool
from app.main import create_app
from app.parts import build_parts
from app.settings import Settings


@pytest.fixture(scope="session")
def settings():
    return Settings()


@pytest.fixture(scope="session")
def pool_and_applied(settings):
    assert settings.db_test_name != settings.db_name
    pool = open_pool(settings, settings.db_test_name)
    with pool.connection() as conn:
        tables = conn.execute(
            "select tablename from pg_tables where schemaname = 'public' "
            "and tableowner = current_user"
        ).fetchall()
        for (name,) in tables:
            conn.execute(f'drop table if exists "{name}" cascade')
        conn.commit()
        applied = migrate(conn)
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
