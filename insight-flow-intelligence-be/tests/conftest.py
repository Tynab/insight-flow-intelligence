"""Shared test setup.

Tests that need PostgreSQL use ``TEST_DATABASE_URL`` and are skipped when it is
not set. The database is reset and loaded with the fictional sample dataset.
"""

import os
from pathlib import Path

import pytest

SAMPLE_DATA = Path(__file__).resolve().parents[1] / "sample-data" / "tvshows"
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "")

# Settings are read at import time by app.main, so set them before any import.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL or "postgresql://unused:unused@127.0.0.1:1/unused"
os.environ["DATA_DIR"] = str(SAMPLE_DATA)
os.environ["OPENAI_API_KEY"] = ""
os.environ["FRONTEND_ORIGIN"] = "http://localhost:3000"

from app.config import get_settings  # noqa: E402

get_settings.cache_clear()

TABLES = [
    "shows",
    "show_votes",
    "air_dates",
    "genre_types",
    "genres",
    "created_by_types",
    "created_by",
    "production_company_types",
    "production_companies",
    "production_country_types",
    "production_countries",
]


@pytest.fixture(autouse=True)
def _fresh_settings():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(scope="session")
def database_url() -> str:
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is not set")
    return TEST_DATABASE_URL


@pytest.fixture
def empty_database(database_url):
    from psycopg import connect

    with connect(database_url) as connection:
        connection.execute("DROP TABLE IF EXISTS " + ", ".join(TABLES) + " CASCADE")
    return database_url


@pytest.fixture
def seeded_database(empty_database):
    from app.seed import seed_database

    assert seed_database() is True
    return empty_database


@pytest.fixture(autouse=True)
def _fresh_rate_limit():
    from app import main

    main.copilot_limiter._hits.clear()
    yield


@pytest.fixture
def client(seeded_database):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session", autouse=True)
def _close_pool_at_exit():
    yield
    from app.database import close_pool

    close_pool()
