import pytest

from app import dashboard
from app.schemas import WidgetPlan
from app.sql_guard import validate_and_limit_sql


def test_overview_plans_pass_the_sql_guard():
    for plan in dashboard.OVERVIEW_PLANS:
        validate_and_limit_sql(plan.sql)


def test_kpi_falls_back_to_first_column(monkeypatch):
    monkeypatch.setattr(dashboard, "fetch_all", lambda sql, timeout_ms=None: [{"total": 42}])
    plan = WidgetPlan(title="Total", chart_type="kpi", sql="SELECT COUNT(*) AS total FROM shows")

    result = dashboard.execute_widget_plan(plan, plan.sql)

    assert result.value_field == "total"


def test_chart_with_unknown_field_is_rejected(monkeypatch):
    monkeypatch.setattr(dashboard, "fetch_all", lambda sql, timeout_ms=None: [{"genre": "Drama", "shows": 3}])
    plan = WidgetPlan(
        title="Genres",
        chart_type="bar",
        sql="SELECT genre, shows FROM genres",
        x_field="genre",
        y_fields=["show_count"],
    )

    with pytest.raises(dashboard.WidgetFieldError, match="show_count"):
        dashboard.execute_widget_plan(plan, plan.sql)


def test_sql_is_hidden_when_requested(monkeypatch):
    monkeypatch.setattr(dashboard, "fetch_all", lambda sql, timeout_ms=None: [{"value": 1}])
    plan = WidgetPlan(title="Total", chart_type="kpi", sql="SELECT COUNT(*) AS value FROM shows")

    assert dashboard.execute_widget_plan(plan, plan.sql, include_sql=False).sql is None
