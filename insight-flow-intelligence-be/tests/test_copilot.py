from types import SimpleNamespace

import pytest

from app import copilot
from app.config import get_settings
from app.schemas import CopilotPlan, WidgetPlan, WidgetResult


def _result(plan: WidgetPlan, sql: str, index: int) -> WidgetResult:
    return WidgetResult(
        id=str(index),
        title=plan.title,
        description=plan.description,
        chart_type=plan.chart_type,
        x_field=plan.x_field,
        y_fields=plan.y_fields,
        value_field=plan.value_field,
        data=[{"value": 1}],
        sql=sql,
        layout={"x": 0, "y": 0, "w": 3, "h": 3},
    )


def _plan(*sqls: str) -> CopilotPlan:
    return CopilotPlan(
        dashboard_title="Test dashboard",
        message="Plan message",
        widgets=[
            WidgetPlan(title=f"Widget {index}", chart_type="kpi", sql=sql) for index, sql in enumerate(sqls)
        ],
    )


@pytest.mark.parametrize(
    ("prompt", "title"),
    [
        ("Top genres please", "Phân bố theo thể loại"),
        ("Thể loại nào nhiều nhất?", "Phân bố theo thể loại"),
        ("Which countries produce the most shows?", "Top quốc gia sản xuất"),
        ("Xu hướng phát hành theo năm", "Số chương trình phát hành theo năm"),
        ("anything else", "Chương trình nổi bật"),
    ],
)
def test_demo_plan_routes_by_keyword(prompt: str, title: str):
    plan = copilot._demo_plan(prompt)
    assert plan.widgets[0].title == title


def test_demo_plans_pass_the_sql_guard():
    for prompt in ("genre", "country", "year", "other"):
        for widget in copilot._demo_plan(prompt).widgets:
            copilot.validate_and_limit_sql(widget.sql)


def test_unsafe_widgets_are_dropped_and_counted(monkeypatch):
    monkeypatch.setattr(
        copilot,
        "_demo_plan",
        lambda prompt: _plan(
            "SELECT COUNT(*) AS value FROM shows",
            "SELECT pg_read_file('/etc/passwd') AS value FROM shows",
        ),
    )
    monkeypatch.setattr(copilot, "execute_widget_plan", _result)

    response = copilot.run_copilot("test")

    assert response.mode == "demo"
    assert [widget.title for widget in response.widgets] == ["Widget 0"]
    assert "1 visual" in response.message


def test_all_widgets_failing_raises_copilot_error(monkeypatch):
    monkeypatch.setattr(copilot, "_demo_plan", lambda prompt: _plan("SELECT * FROM users"))

    with pytest.raises(copilot.CopilotError, match="unknown tables"):
        copilot.run_copilot("test")


def test_unexpected_widget_errors_are_not_leaked(monkeypatch):
    def boom(plan, sql, index):
        raise RuntimeError("internal detail: host 10.0.0.5 refused")

    monkeypatch.setattr(copilot, "_demo_plan", lambda prompt: _plan("SELECT COUNT(*) AS value FROM shows"))
    monkeypatch.setattr(copilot, "execute_widget_plan", boom)

    with pytest.raises(copilot.CopilotError) as caught:
        copilot.run_copilot("test")
    assert "10.0.0.5" not in str(caught.value)


def test_openai_mode_uses_planner_and_insight(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    get_settings.cache_clear()
    monkeypatch.setattr(copilot, "_openai_plan", lambda prompt: _plan("SELECT COUNT(*) AS value FROM shows"))
    monkeypatch.setattr(copilot, "_openai_insight", lambda prompt, plan, results: "Insight text")
    monkeypatch.setattr(copilot, "execute_widget_plan", _result)

    response = copilot.run_copilot("test")

    assert response.mode == "openai"
    assert response.message == "Insight text"


def test_openai_insight_failure_falls_back_to_plan_message(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    get_settings.cache_clear()

    def fail(*args):
        raise TimeoutError

    monkeypatch.setattr(copilot, "_openai_plan", lambda prompt: _plan("SELECT COUNT(*) AS value FROM shows"))
    monkeypatch.setattr(copilot, "_openai_insight", fail)
    monkeypatch.setattr(copilot, "execute_widget_plan", _result)

    assert copilot.run_copilot("test").message == "Plan message"


def test_openai_planner_failure_is_reported_as_unavailable(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    get_settings.cache_clear()

    def fail(prompt):
        raise ConnectionError("network down")

    monkeypatch.setattr(copilot, "_openai_plan", fail)

    with pytest.raises(copilot.CopilotUnavailableError):
        copilot.run_copilot("test")


def test_parsed_plan_reads_message_content_and_refusals():
    plan = _plan("SELECT COUNT(*) AS value FROM shows")
    response = SimpleNamespace(
        output_parsed=None,
        output=[SimpleNamespace(type="message", content=[SimpleNamespace(parsed=plan, refusal=None)])],
    )
    assert copilot._parsed_plan(response) is plan

    refused = SimpleNamespace(
        output_parsed=None,
        output=[SimpleNamespace(type="message", content=[SimpleNamespace(parsed=None, refusal="no")])],
    )
    with pytest.raises(ValueError, match="no"):
        copilot._parsed_plan(refused)
