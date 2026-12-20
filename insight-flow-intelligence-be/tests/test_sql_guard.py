import pytest

from app.sql_guard import UnsafeQueryError, validate_and_limit_sql


def test_adds_limit_to_select():
    sql = validate_and_limit_sql("SELECT name FROM shows ORDER BY popularity DESC")
    assert sql.endswith("LIMIT 500")


def test_keeps_small_limit():
    assert validate_and_limit_sql("SELECT name FROM shows LIMIT 10").endswith("LIMIT 10")


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT name FROM shows LIMIT 100000",
        "SELECT name FROM shows LIMIT ALL",
        "SELECT name FROM shows LIMIT 400 + 400",
        "SELECT name FROM shows UNION SELECT name FROM shows LIMIT 9999",
    ],
)
def test_caps_large_or_computed_limits(sql: str):
    assert validate_and_limit_sql(sql).endswith("LIMIT 500")


def test_strips_trailing_semicolon():
    assert validate_and_limit_sql("SELECT name FROM shows;").startswith("SELECT name FROM shows")


def test_allows_nested_and_recursive_ctes():
    validate_and_limit_sql(
        "WITH x AS (SELECT 1 AS a FROM shows) SELECT (SELECT a FROM x), "
        "(WITH x AS (SELECT name FROM shows) SELECT COUNT(*) FROM x) FROM shows"
    )
    validate_and_limit_sql(
        "WITH RECURSIVE r(n) AS (SELECT 1 FROM shows UNION ALL SELECT n + 1 FROM r WHERE n < 5) SELECT n FROM r"
    )


def test_allows_cte():
    sql = validate_and_limit_sql("WITH ranked AS (SELECT name FROM shows) SELECT name FROM ranked")
    assert sql.startswith("WITH")


@pytest.mark.parametrize(
    "sql",
    [
        # Words that used to trip the keyword filter inside string literals.
        "SELECT name FROM shows WHERE name ILIKE '%Show%'",
        "SELECT name FROM shows WHERE name = 'Update Desk'",
        "SELECT REPLACE(name, ' ', '-') AS slug FROM shows",
        "SELECT gt.genre_name AS genre, COUNT(*) AS shows FROM genres g "
        "JOIN genre_types gt ON gt.genre_type_id = g.genre_type_id GROUP BY gt.genre_name",
        "SELECT EXTRACT(YEAR FROM date)::int AS year, COUNT(*) AS shows FROM air_dates GROUP BY year",
        "SELECT DATE_TRUNC('month', date) AS month, COUNT(*) AS n FROM air_dates GROUP BY 1",
        "SELECT name, RANK() OVER (ORDER BY popularity DESC) AS rank FROM shows",
        "SELECT PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY vote_average) AS value FROM show_votes",
        "SELECT WIDTH_BUCKET(vote_average, 0, 10, 10) AS bucket, COUNT(*) AS n FROM show_votes GROUP BY 1",
        "SELECT COALESCE(name, 'n/a') AS name FROM public.shows",
    ],
)
def test_allows_ordinary_analytics(sql: str):
    validate_and_limit_sql(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "",
        "DELETE FROM shows",
        "DROP TABLE shows",
        "UPDATE shows SET name = 'x'",
        "SELECT * FROM users",
        "SELECT 1; SELECT 2",
        "SELECT 1",
        "SELECT pg_sleep(10)",
        "SELECT name FROM shows WHERE pg_sleep(10) IS NULL",
        "SELECT pg_read_file('/etc/passwd') AS x FROM shows",
        "SELECT lo_import('/etc/passwd') FROM shows",
        "SELECT set_config('statement_timeout', '0', false) FROM shows",
        "SELECT current_setting('server_version') FROM shows",
        "SELECT query_to_xml('select 1', true, true, '') FROM shows",
        "SELECT version() FROM shows",
        "SELECT * FROM pg_ls_dir('/')",
        "SELECT x FROM shows, LATERAL dblink('host=evil', 'select 1') AS t(x int)",
        "SELECT name FROM pg_catalog.shows",
        "SELECT usename FROM pg_catalog.pg_user",
        "SELECT table_name FROM information_schema.tables",
        "SELECT name INTO copied FROM shows",
        "SELECT * FROM shows FOR UPDATE",
        "SELECT * FROM shows FOR SHARE",
        "WITH gone AS (DELETE FROM shows RETURNING *) SELECT * FROM gone",
        "SELECT unknown_function(name) FROM shows",
        # A CTE named after a system table must not hide the real table.
        "WITH pg_settings AS (SELECT name, setting FROM pg_settings) SELECT p.* FROM pg_settings p, shows",
        "WITH \"PG_SHADOW\" AS (SELECT 1) SELECT (SELECT string_agg(usename, ',') FROM pg_shadow) AS v FROM shows",
        "SELECT (SELECT 1 FROM pg_shadow), (WITH pg_shadow AS (SELECT 1) SELECT 1 FROM pg_shadow) FROM shows",
        "WITH users AS (SELECT * FROM users) SELECT * FROM users, shows",
        "SELECT (SELECT 1 FROM secrets), (WITH secrets AS (SELECT 1) SELECT 1 FROM secrets) FROM shows",
        "SELECT x FROM shows, LATERAL (SELECT 1 AS x FROM pg_user) AS t",
        "SELECT name FROM shows WHERE show_id IN (SELECT pid FROM pg_stat_activity)",
        'SELECT name FROM "SHOWS"',
        # Functions that turn a small query into a huge result.
        "SELECT repeat('x', 100000000) AS v FROM shows",
        "SELECT lpad('x', 100000000) AS v FROM shows",
        "SELECT * FROM generate_series(1, 1000000000) AS g, shows",
        "SELEKT name FROM shows",
    ],
)
def test_rejects_unsafe_queries(sql: str):
    with pytest.raises(UnsafeQueryError):
        validate_and_limit_sql(sql)
