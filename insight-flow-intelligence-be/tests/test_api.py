"""End-to-end tests against PostgreSQL loaded with the sample dataset."""

import pytest
from psycopg import errors

from app.database import fetch_all
from app.seed import seed_database


def test_health_reports_loaded_dataset(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok", "dataset": "loaded"}


def test_meta_reports_demo_mode(client):
    body = client.get("/api/meta").json()
    assert body["copilot_mode"] == "demo"
    assert body["dataset"] == "TMDB TV Shows"


def test_overview_returns_every_widget_with_data(client):
    response = client.get("/api/dashboard/overview")
    assert response.status_code == 200
    widgets = response.json()["widgets"]
    assert len(widgets) == 8
    assert all(widget["data"] for widget in widgets)
    assert all(widget["sql"] is None for widget in widgets)
    total = next(widget for widget in widgets if widget["title"] == "Total shows")
    assert total["data"][0]["value"] == 60


@pytest.mark.parametrize(
    "prompt", ["top genres", "Quốc gia nào sản xuất nhiều nhất?", "xu hướng theo năm", "hello"]
)
def test_demo_copilot_builds_a_dashboard(client, prompt):
    response = client.post("/api/copilot/query", json={"prompt": prompt})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["mode"] == "demo"
    assert body["widgets"] and body["widgets"][0]["data"]
    assert "LIMIT" in body["widgets"][0]["sql"]


def test_copilot_rejects_blank_prompt(client):
    assert client.post("/api/copilot/query", json={"prompt": "   "}).status_code == 422


def test_cors_allows_only_the_frontend_origin(client):
    allowed = client.get("/api/meta", headers={"Origin": "http://localhost:3000"})
    other = client.get("/api/meta", headers={"Origin": "https://evil.example"})
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert "access-control-allow-origin" not in other.headers


def test_queries_run_read_only(seeded_database):
    with pytest.raises(errors.ReadOnlySqlTransaction):
        fetch_all("DELETE FROM shows")
    assert fetch_all("SELECT COUNT(*) AS n FROM shows")[0]["n"] == 60


def test_query_rows_are_capped(seeded_database, monkeypatch):
    monkeypatch.setenv("MAX_QUERY_ROWS", "5")
    from app.config import get_settings

    get_settings.cache_clear()
    assert len(fetch_all("SELECT show_id FROM shows")) == 5


def test_seed_is_idempotent(seeded_database):
    assert seed_database() is True
    assert fetch_all("SELECT COUNT(*) AS n FROM shows")[0]["n"] == 60


def test_missing_dataset_does_not_crash(empty_database, monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    from app.config import get_settings

    get_settings.cache_clear()
    assert seed_database() is False
    assert fetch_all("SELECT COUNT(*) AS n FROM shows")[0]["n"] == 0
