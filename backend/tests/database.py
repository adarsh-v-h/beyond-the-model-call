from psycopg_pool import ConnectionPool

from app.db import migrate, open_pool
from app.settings import Settings


def fresh_database(settings: Settings) -> tuple[ConnectionPool, list[str]]:
    assert settings.db_test_name != settings.db_name
    pool = open_pool(settings, settings.db_test_name)
    with pool.connection() as conn:
        tables = conn.execute(
            "select tablename from pg_tables where schemaname = 'public' "
            "and tableowner = current_user"
        ).fetchall()
        for (name,) in tables:
            conn.execute(f'drop table if exists "{name}" cascade')
        conn.execute("drop extension if exists pg_trgm")
        conn.commit()
        applied = migrate(conn)
    return pool, applied
