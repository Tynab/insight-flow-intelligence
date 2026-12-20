import pytest
from pydantic import ValidationError

from app.schemas import CopilotRequest, WidgetPlan


def test_kpi_defaults_missing_value_field():
    plan = WidgetPlan(
        title="Total releases",
        chart_type="kpi",
        sql="SELECT COUNT(*) AS total_releases FROM air_dates",
    )

    assert plan.value_field == "value"


def test_chart_requires_axes():
    with pytest.raises(ValidationError):
        WidgetPlan(title="Genres", chart_type="bar", sql="SELECT 1 AS x FROM shows")


def test_table_does_not_require_axes():
    plan = WidgetPlan(title="Detail", chart_type="table", sql="SELECT name FROM shows")
    assert plan.x_field is None


def test_prompt_is_trimmed_and_blank_prompt_rejected():
    assert CopilotRequest(prompt="  top genres  ").prompt == "top genres"
    with pytest.raises(ValidationError):
        CopilotRequest(prompt="     ")
