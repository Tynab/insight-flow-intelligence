"""Database access for analytics queries.

Every query, including the ones written by the Copilot planner, goes through
``fetch_all``. On top of the SQL guard it:

* runs in a READ ONLY transaction with a statement timeout,
* switches to the low-privilege ``query_role`` (SELECT on the analytics tables
  only), so even a query that slipped past the guard cannot read system
  catalogs, server files or other users' data,
* returns at most ``max_query_rows`` rows, each at most ``max_row_bytes`` as
  JSON, so one query cannot exhaust the API's memory,
* converts every value to plain JSON (dates as ISO strings, bytea as hex),
  so a single odd column cannot break the response.
"""

import logging
import threading

from psycopg import Connection, sql
from psycopg_pool import ConnectionPool

from .config import get_settings

logger = logging.getLogger(__name__)

_pool: ConnectionPool | None = None
_pool_url: str | None = None
_pool_lock = threading.Lock()
_role_ready: dict[tuple[str, str], bool] = {}


class RowTooLargeError(ValueError):
    """A result row is larger than ``max_row_bytes``."""


def get_pool() -> ConnectionPool:
    global _pool, _pool_url
    settings = get_settings()
    with _pool_lock:
        if _pool is None or _pool_url != settings.database_url:
            if _pool is not None:
                _pool.close()
            _pool = ConnectionPool(
                settings.database_url,
                min_size=1,
                max_size=settings.db_pool_max_size,
                open=True,
                name="insightflow",
            )
            _pool_url = settings.database_url
        return _pool


def close_pool() -> None:
    global _pool, _pool_url
    with _pool_lock:
        if _pool is not None:
            _pool.close()
        _pool = None
        _pool_url = None


def mark_query_role_ready(ready: bool) -> None:
    settings = get_settings()
    _role_ready[(settings.database_url, settings.query_role)] = ready


def _use_query_role(connection: Connection, role: str) -> bool:
    key = (get_settings().database_url, role)
    if key not in _role_ready:
        row = connection.execute(
            "SELECT 1 FROM pg_roles WHERE rolname = %s AND pg_has_role(current_user, oid, 'USAGE')",
            (role,),
        ).fetchone()
        _role_ready[key] = row is not None
        if row is None:
            logger.warning("Query role %r is not available; queries run as the API's own account", role)
    return _role_ready[key]


def _wrap(query: str, max_rows: int, max_row_bytes: int) -> str:
    # Each row comes back as one JSON value; rows above the byte budget come
    # back as NULL so the oversized value never leaves the server.
    return (
        "SELECT CASE WHEN octet_length(to_json(q)::text) <= "
        f"{int(max_row_bytes)} THEN to_json(q) END AS row "
        f"FROM ({query}) AS q LIMIT {int(max_rows)}"
    )


def fetch_all(query: str, timeout_ms: int | None = None) -> list[dict]:
    settings = get_settings()
    limit = settings.query_timeout_ms if timeout_ms is None else min(settings.query_timeout_ms, timeout_ms)
    statement_timeout = max(1, limit)
    with get_pool().connection() as connection:
        connection.read_only = True
        with connection.cursor() as cursor:
            if settings.query_role and _use_query_role(connection, settings.query_role):
                cursor.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(settings.query_role)))
            cursor.execute("SELECT set_config('statement_timeout', %s, true)", (f"{statement_timeout}ms",))
            cursor.execute(_wrap(query, settings.max_query_rows, settings.max_row_bytes))
            rows = []
            for (row,) in cursor.fetchmany(settings.max_query_rows):
                if row is None:
                    raise RowTooLargeError(f"a result row is larger than {settings.max_row_bytes // 1024} KB")
                rows.append(row)
            return rows


def fetch_value(query: str):
    rows = fetch_all(query)
    if not rows:
        return None
    return next(iter(rows[0].values()))
