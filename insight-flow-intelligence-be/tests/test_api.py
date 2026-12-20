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


@pytest.mark.parametrize("prompt", ["top genres", "Quốc gia nào sản xuất nhiều nhất?", "xu hướng theo năm", "hello"])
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
    from psycopg import Error

    # Statements can only run as a subquery, so a DELETE is not even valid SQL here.
    with pytest.raises(Error):
        fetch_all("DELETE FROM shows")
    with pytest.raises(errors.ReadOnlySqlTransaction):
        fetch_all("SELECT lo_create(0) AS oid")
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


def test_queries_cannot_read_system_catalogs_even_past_the_guard(seeded_database):
    # These run straight through fetch_all, as if the SQL guard had missed them.
    with pytest.raises(errors.InsufficientPrivilege):
        fetch_all("SELECT usename, passwd FROM pg_shadow")
    with pytest.raises(errors.InsufficientPrivilege):
        fetch_all("SELECT pg_read_file('PG_VERSION') AS v")
    assert fetch_all("SELECT setting FROM pg_settings WHERE name = 'data_directory'") == []


def test_oversized_rows_are_refused(seeded_database):
    from app.database import RowTooLargeError

    with pytest.raises(RowTooLargeError):
        fetch_all("SELECT repeat('x', 200000) AS v FROM shows LIMIT 1")


def test_values_come_back_as_plain_json(seeded_database):
    row = fetch_all(
        "SELECT decode('ff', 'hex') AS raw, DATE '2024-01-02' AS day, 1.50::numeric AS amount, "
        "'NaN'::float8 AS nan FROM shows LIMIT 1"
    )[0]
    assert row["raw"] == "\\xff"
    assert row["day"] == "2024-01-02"
    assert row["amount"] == 1.5
    import json

    json.dumps(row)


def test_column_order_is_kept(seeded_database):
    row = fetch_all("SELECT 1 AS zeta, 2 AS alpha, 3 AS mid FROM shows LIMIT 1")[0]
    assert list(row) == ["zeta", "alpha", "mid"]


def test_one_odd_widget_does_not_break_the_response(client, monkeypatch):
    from app import copilot
    from app.schemas import CopilotPlan, WidgetPlan

    plan = CopilotPlan(
        dashboard_title="Mixed",
        message="Mixed widgets",
        widgets=[
            WidgetPlan(title="Binary", chart_type="kpi", sql="SELECT decode('ff', 'hex') AS value FROM shows"),
            WidgetPlan(title="Leaky cast", chart_type="kpi", sql="SELECT CAST(MAX(name) AS int) AS value FROM shows"),
            WidgetPlan(title="Count", chart_type="kpi", sql="SELECT COUNT(*) AS value FROM shows"),
        ],
    )
    monkeypatch.setattr(copilot, "_demo_plan", lambda prompt: plan)

    response = client.post("/api/copilot/query", json={"prompt": "mixed widgets"})

    assert response.status_code == 200, response.text
    body = response.json()
    assert [widget["title"] for widget in body["widgets"]] == ["Binary", "Count"]
    names = {row["name"] for row in fetch_all("SELECT name FROM shows")}
    assert not any(name in body["message"] for name in names)


def test_copilot_is_rate_limited(client, monkeypatch):
    from app import main

    monkeypatch.setattr(main.copilot_limiter, "limit", 1)
    assert client.post("/api/copilot/query", json={"prompt": "top genres"}).status_code == 200
    limited = client.post("/api/copilot/query", json={"prompt": "top genres"})
    assert limited.status_code == 429
    assert int(limited.headers["retry-after"]) >= 1


def test_connections_are_pooled(seeded_database):
    from app.database import get_pool

    assert get_pool() is get_pool()
