from collections.abc import Sequence
from typing import Any

from psycopg import Connection, connect
from psycopg.rows import dict_row

from .config import get_settings


def get_connection() -> Connection:
    return connect(get_settings().database_url, row_factory=dict_row)


def fetch_all(sql: str, params: Sequence[Any] | None = None) -> list[dict]:
    """Run one read-only query and return at most ``max_query_rows`` rows.

    The transaction is READ ONLY and has a statement timeout, so even a query
    that slipped past the SQL guard cannot write or run for long.
    """

    settings = get_settings()
    with get_connection() as connection:
        connection.read_only = True
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('statement_timeout', %s, true)",
                (f"{settings.query_timeout_ms}ms",),
            )
            cursor.execute(sql, params)
            return [dict(row) for row in cursor.fetchmany(settings.max_query_rows)]


def fetch_value(sql: str, params: Sequence[Any] | None = None):
    rows = fetch_all(sql, params)
    if not rows:
        return None
    return next(iter(rows[0].values()))
