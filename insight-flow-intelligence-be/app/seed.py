import logging
from pathlib import Path

from psycopg import Error as DatabaseError
from psycopg import connect, sql

from .config import get_settings
from .database import mark_query_role_ready

logger = logging.getLogger(__name__)

TABLES = {
    "shows": (
        "show_id,name,number_of_seasons,number_of_episodes,adult,in_production,"
        "original_name,popularity,eposide_run_time,type_id,status_id"
    ),
    "show_votes": "vote_count,vote_average,show_id",
    "air_dates": "is_first,show_id,date",
    "genre_types": "genre_type_id,genre_name",
    "genres": "show_id,genre_type_id",
    "created_by_types": "created_by_type_id,created_by_name",
    "created_by": "show_id,created_by_type_id",
    "production_company_types": ("production_company_type_id,production_company_name"),
    "production_companies": "show_id,production_company_type_id",
    "production_country_types": ("production_country_type_id,production_country_name"),
    "production_countries": "show_id,production_country_type_id",
}

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS shows (
    show_id BIGINT PRIMARY KEY,
    name TEXT,
    number_of_seasons INTEGER,
    number_of_episodes INTEGER,
    adult BOOLEAN,
    in_production BOOLEAN,
    original_name TEXT,
    popularity DOUBLE PRECISION,
    eposide_run_time INTEGER,
    type_id INTEGER,
    status_id INTEGER
);
CREATE TABLE IF NOT EXISTS show_votes (
    vote_count INTEGER,
    vote_average DOUBLE PRECISION,
    show_id BIGINT PRIMARY KEY
);
CREATE TABLE IF NOT EXISTS air_dates (
    is_first BOOLEAN,
    show_id BIGINT,
    date DATE
);
CREATE TABLE IF NOT EXISTS genre_types (
    genre_type_id INTEGER PRIMARY KEY,
    genre_name TEXT
);
CREATE TABLE IF NOT EXISTS genres (
    show_id BIGINT,
    genre_type_id INTEGER
);
CREATE TABLE IF NOT EXISTS created_by_types (
    created_by_type_id BIGINT PRIMARY KEY,
    created_by_name TEXT
);
CREATE TABLE IF NOT EXISTS created_by (
    show_id BIGINT,
    created_by_type_id BIGINT
);
CREATE TABLE IF NOT EXISTS production_company_types (
    production_company_type_id BIGINT PRIMARY KEY,
    production_company_name TEXT
);
CREATE TABLE IF NOT EXISTS production_companies (
    show_id BIGINT,
    production_company_type_id BIGINT
);
CREATE TABLE IF NOT EXISTS production_country_types (
    production_country_type_id INTEGER PRIMARY KEY,
    production_country_name TEXT
);
CREATE TABLE IF NOT EXISTS production_countries (
    show_id BIGINT,
    production_country_type_id INTEGER
);
"""

INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_votes_average ON show_votes (vote_average DESC);
CREATE INDEX IF NOT EXISTS idx_shows_popularity ON shows (popularity DESC);
CREATE INDEX IF NOT EXISTS idx_air_dates_show ON air_dates (show_id);
CREATE INDEX IF NOT EXISTS idx_air_dates_date ON air_dates (date);
CREATE INDEX IF NOT EXISTS idx_genres_show ON genres (show_id);
CREATE INDEX IF NOT EXISTS idx_genres_type ON genres (genre_type_id);
CREATE INDEX IF NOT EXISTS idx_countries_show ON production_countries (show_id);
CREATE INDEX IF NOT EXISTS idx_countries_type ON production_countries (production_country_type_id);
"""


def _copy_csv(cursor, table: str, columns: str, csv_path: Path) -> None:
    copy_sql = f"COPY {table} ({columns}) FROM STDIN WITH (FORMAT CSV, HEADER TRUE, FORCE_NULL ({columns}))"
    with csv_path.open("r", encoding="utf-8-sig", newline="") as source:
        with cursor.copy(copy_sql) as copy:
            while chunk := source.read(1024 * 1024):
                copy.write(chunk)


# Any constant works; it only has to be the same for every API process so that
# two workers starting together do not load the dataset twice.
SEED_LOCK_ID = 74_221_901


def _prepare_query_role(connection, role: str) -> bool:
    """Create the NOLOGIN read-only role used for analytics queries.

    It may only SELECT the analytics tables, so a query running as this role
    cannot read system catalogs, files or anything else. Returns False (and
    the API keeps working as its own account) when the API's account is not
    allowed to create roles.
    """

    if not role:
        return False
    ident = sql.Identifier(role)
    try:
        with connection.transaction():
            exists = connection.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone()
            if not exists:
                connection.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(ident))
            connection.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(ident))
            connection.execute(
                sql.SQL("GRANT SELECT ON {} TO {}").format(
                    sql.SQL(", ").join(sql.Identifier(table) for table in TABLES), ident
                )
            )
            is_member = connection.execute("SELECT pg_has_role(current_user, %s, 'USAGE')", (role,)).fetchone()[0]
            if not is_member:
                connection.execute(sql.SQL("GRANT {} TO CURRENT_USER").format(ident))
    except DatabaseError as exc:
        logger.warning("Could not prepare the read-only query role %r: %s", role, exc)
        return False
    return True


def seed_database() -> bool:
    """Create the schema and load the CSV dataset once.

    Returns True when the dataset is available. A missing dataset is logged
    instead of raised, so the API still starts and /health can report it.
    """

    settings = get_settings()
    data_dir = Path(settings.data_dir)

    with connect(settings.database_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", (SEED_LOCK_ID,))
            cursor.execute(SCHEMA_SQL)
            mark_query_role_ready(_prepare_query_role(connection, settings.query_role))
            cursor.execute("SELECT COUNT(*) FROM shows")
            if cursor.fetchone()[0] > 0:
                connection.commit()
                logger.info("TV shows dataset already loaded")
                return True

            missing = [str(data_dir / f"{table}.csv") for table in TABLES if not (data_dir / f"{table}.csv").is_file()]
            if missing:
                connection.commit()
                logger.warning(
                    "TV shows dataset not loaded; missing files in %s: %s",
                    data_dir,
                    ", ".join(Path(path).name for path in missing),
                )
                return False

            logger.info("Loading TV shows dataset from %s", data_dir)
            for table, columns in TABLES.items():
                _copy_csv(cursor, table, columns, data_dir / f"{table}.csv")
                logger.info("Loaded %s", table)

            cursor.execute(INDEX_SQL)
            connection.commit()
            logger.info("Dataset loading complete")
            return True
