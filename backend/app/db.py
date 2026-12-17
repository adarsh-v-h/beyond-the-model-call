from pathlib import Path

from pgvector.psycopg import register_vector
from psycopg import Connection
from psycopg.conninfo import make_conninfo
from psycopg_pool import ConnectionPool

from app.settings import Settings

MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "migrations"


def open_pool(settings: Settings, dbname: str) -> ConnectionPool:
    conninfo = make_conninfo(
        host=settings.db_host,
        port=settings.db_port,
        user=settings.db_user,
        password=settings.db_password.get_secret_value(),
        dbname=dbname,
    )
    return ConnectionPool(
        conninfo,
        min_size=1,
        max_size=10,
        open=True,
        configure=register_vector,
    )


def migrate(conn: Connection) -> list[str]:
    conn.execute(
        "create table if not exists schema_migrations ("
        "name text primary key, applied_at timestamptz not null default now())"
    )
    conn.commit()
    done = {row[0] for row in conn.execute("select name from schema_migrations")}
    conn.commit()
    applied = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if path.name in done:
            continue
        with conn.transaction():
            conn.execute(path.read_text())
            conn.execute("insert into schema_migrations (name) values (%s)", (path.name,))
        applied.append(path.name)
    conn.commit()
    return applied
