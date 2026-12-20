import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor, wait

from openai import OpenAI
from psycopg import Error as DatabaseError

from .config import get_settings
from .dashboard import WidgetFieldError, execute_widget_plan
from .database import RowTooLargeError
from .schemas import CopilotInsight, CopilotPlan, CopilotResponse, WidgetPlan
from .sql_guard import UnsafeQueryError, validate_and_limit_sql

logger = logging.getLogger(__name__)


class CopilotError(ValueError):
    """The request could not be turned into a dashboard (shown to the user)."""


class CopilotUnavailableError(RuntimeError):
    """The language model could not be reached or did not return a plan."""


class Deadline:
    """Time budget shared by every step of one Copilot request."""

    def __init__(self, seconds: float):
        self._end = time.monotonic() + seconds

    def remaining(self) -> float:
        return max(0.0, self._end - time.monotonic())


# Steps that still need this much time are skipped instead of started.
MIN_STEP_SECONDS = 2.0
MAX_EVIDENCE_TEXT = 200
VIETNAMESE_CHARS = re.compile("[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]", re.IGNORECASE)


def _client(timeout: float) -> OpenAI:
    settings = get_settings()
    # No automatic retry: a retry could silently double the time the user waits.
    return OpenAI(
        api_key=settings.openai_api_key,
        timeout=min(settings.openai_timeout_seconds, timeout),
        max_retries=0,
    )


def _is_vietnamese(text: str) -> bool:
    return bool(VIETNAMESE_CHARS.search(text))


def _failed_widgets_note(prompt: str, count: int) -> str:
    if _is_vietnamese(prompt):
        return f" Có {count} visual không thể tạo do truy vấn không hợp lệ."
    return f" {count} visual(s) could not be created because their queries failed."


def _short(value):
    if isinstance(value, str) and len(value) > MAX_EVIDENCE_TEXT:
        return value[:MAX_EVIDENCE_TEXT] + "…"
    return value


SCHEMA_CONTEXT = """
PostgreSQL analytics schema:
- shows(show_id, name, number_of_seasons, number_of_episodes, adult,
  in_production, original_name, popularity, eposide_run_time, type_id, status_id)
- show_votes(show_id, vote_count, vote_average)
- air_dates(show_id, is_first, date)
- genre_types(genre_type_id, genre_name)
- genres(show_id, genre_type_id)
- created_by_types(created_by_type_id, created_by_name)
- created_by(show_id, created_by_type_id)
- production_company_types(production_company_type_id, production_company_name)
- production_companies(show_id, production_company_type_id)
- production_country_types(production_country_type_id, production_country_name)
- production_countries(show_id, production_country_type_id)

Join facts using show_id. Join lookup tables using their matching *_type_id.
Ratings are from 0 to 10. popularity is a positive score. air_dates.date is a
PostgreSQL DATE. The source column is intentionally named eposide_run_time.
"""

SYSTEM_PROMPT = f"""
You are the visualization planner for a TV shows business intelligence app.
Turn each user request into a complete replacement dashboard, not widgets to
append to an existing overview.

Success criteria:
- Give the dashboard a short, specific title in the user's language.
- Return 3-6 widgets that together answer the question. Prefer 2-4 KPI cards
  for the most decision-useful scalar metrics plus 1-3 supporting charts or a
  detail table. Do not include unrelated catalog-overview widgets.
- Every SQL statement is a single read-only PostgreSQL SELECT or WITH query.
- Use only the documented schema and exact column names.
- Select only fields needed by the visual and use clear lowercase aliases.
- Aggregate before returning data and limit detail/table queries to 50 rows.
- For historical/current-period questions, exclude future dates with
  air_dates.date <= CURRENT_DATE unless the user explicitly asks for forecasts.
- Use KPI for one scalar, line/area for time, bar for category comparison, pie
  only for at most seven parts, scatter for relationships, and table for detail.
- For every KPI, select exactly one scalar aliased as value and set value_field
  to value (for example: SELECT COUNT(*) AS value FROM shows).
- x_field, y_fields, series_field and value_field must exactly match SQL aliases.
- Respond in the same language as the user.
- message briefly states what the dashboard measures. Do not invent findings;
  a separate step will write insights after the queries have run.
- If the request is ambiguous, create a sensible overview instead of guessing
  unsupported business facts.

{SCHEMA_CONTEXT}
"""


def _parsed_plan(response) -> CopilotPlan:
    parsed = getattr(response, "output_parsed", None)
    if isinstance(parsed, CopilotPlan):
        return parsed
    for output in response.output:
        if getattr(output, "type", None) != "message":
            continue
        for item in output.content:
            value = getattr(item, "parsed", None)
            if isinstance(value, CopilotPlan):
                return value
            refusal = getattr(item, "refusal", None)
            if refusal:
                raise ValueError(refusal)
    raise ValueError("OpenAI did not return a dashboard plan")


def _openai_plan(prompt: str, timeout: float = 60.0) -> CopilotPlan:
    settings = get_settings()
    response = _client(timeout).responses.parse(
        model=settings.openai_model,
        reasoning={"effort": "low"},
        input=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        text_format=CopilotPlan,
    )
    return _parsed_plan(response)


def _openai_insight(prompt: str, plan: CopilotPlan, results: list, timeout: float = 60.0) -> str:
    settings = get_settings()
    evidence = [
        {
            "title": widget.title,
            "description": widget.description,
            "data": [{key: _short(value) for key, value in row.items()} for row in widget.data[:25]],
        }
        for widget in results
    ]
    response = _client(timeout).responses.parse(
        model=settings.openai_model,
        reasoning={"effort": "low"},
        input=[
            {
                "role": "system",
                "content": (
                    "Write a concise, data-grounded BI insight in the same language "
                    "as the user. Lead with the answer, cite 2-4 important values or "
                    "comparisons visible in the supplied query results, and mention "
                    "a material caveat only if needed. Use 2-4 sentences. Never add "
                    "facts that are absent from the evidence."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "question": prompt,
                        "dashboard_title": plan.dashboard_title,
                        "query_results": evidence,
                    },
                    ensure_ascii=False,
                    default=str,
                ),
            },
        ],
        text_format=CopilotInsight,
    )
    parsed = getattr(response, "output_parsed", None)
    if isinstance(parsed, CopilotInsight):
        return parsed.message
    for output in response.output:
        for item in getattr(output, "content", []):
            value = getattr(item, "parsed", None)
            if isinstance(value, CopilotInsight):
                return value.message
    return plan.message


def _demo_plan(prompt: str) -> CopilotPlan:
    normalized = prompt.lower()
    if any(word in normalized for word in ("genre", "thể loại")):
        widgets = [
            WidgetPlan(
                title="Phân bố theo thể loại",
                description="Top 10 thể loại có nhiều chương trình nhất",
                chart_type="bar",
                sql="""
                    SELECT gt.genre_name AS genre, COUNT(*) AS shows
                    FROM genres g JOIN genre_types gt
                      ON gt.genre_type_id = g.genre_type_id
                    GROUP BY gt.genre_name ORDER BY shows DESC LIMIT 10
                """,
                x_field="genre",
                y_fields=["shows"],
                number_format="compact",
            )
        ]
    elif any(word in normalized for word in ("country", "countries", "quốc gia")):
        widgets = [
            WidgetPlan(
                title="Top quốc gia sản xuất",
                description="Các quốc gia có nhiều chương trình nhất",
                chart_type="pie",
                sql="""
                    SELECT pct.production_country_name AS country, COUNT(*) AS shows
                    FROM production_countries pc
                    JOIN production_country_types pct
                      ON pct.production_country_type_id = pc.production_country_type_id
                    GROUP BY pct.production_country_name
                    ORDER BY shows DESC LIMIT 7
                """,
                x_field="country",
                y_fields=["shows"],
                number_format="compact",
            )
        ]
    elif any(word in normalized for word in ("year", "năm", "trend", "xu hướng")):
        widgets = [
            WidgetPlan(
                title="Số chương trình phát hành theo năm",
                description="Xu hướng phát hành trong 20 năm gần nhất",
                chart_type="area",
                sql="""
                    SELECT year, shows
                    FROM (
                        SELECT EXTRACT(YEAR FROM date)::int AS year,
                               COUNT(*) AS shows
                        FROM air_dates
                        WHERE date IS NOT NULL AND date <= CURRENT_DATE
                        GROUP BY year ORDER BY year DESC LIMIT 20
                    ) recent_years
                    ORDER BY year
                """,
                x_field="year",
                y_fields=["shows"],
                number_format="compact",
            )
        ]
    else:
        widgets = [
            WidgetPlan(
                title="Chương trình nổi bật",
                description="Top chương trình theo độ phổ biến",
                chart_type="bar",
                sql="""
                    SELECT name, ROUND(popularity::numeric, 1) AS popularity
                    FROM shows ORDER BY popularity DESC NULLS LAST LIMIT 10
                """,
                x_field="name",
                y_fields=["popularity"],
                number_format="decimal",
            )
        ]
    return CopilotPlan(
        dashboard_title="Phân tích theo yêu cầu",
        message="Đã tạo visual từ dữ liệu mẫu. Thêm OPENAI_API_KEY để dùng lập kế hoạch linh hoạt hơn.",
        widgets=widgets,
    )


def _widget_error(exc: Exception) -> str:
    """A short reason for a failed visual that never echoes data or server details."""

    if isinstance(exc, (UnsafeQueryError, WidgetFieldError, RowTooLargeError)):
        return str(exc)
    if isinstance(exc, TimeoutError):
        return "the query took too long"
    if isinstance(exc, DatabaseError):
        # PostgreSQL messages can quote values from the data (for example a
        # failed cast), so only the error class is reported.
        state = exc.sqlstate or ""
        if state == "57014":
            return "the query took too long"
        if state.startswith("42"):
            return "the query refers to a column or table that does not exist, or is invalid"
        if state.startswith("22"):
            return "the query hit a data conversion error"
        if state.startswith("53") or state.startswith("54"):
            return "the query needed too many resources"
        return "the query failed"
    return "the query could not be run"


def _run_widgets(plan: CopilotPlan, deadline: Deadline) -> tuple[list, list[str]]:
    """Validate and run every widget concurrently within the deadline."""

    results: list = [None] * len(plan.widgets)
    errors: list[str] = []
    runnable = []
    for index, widget_plan in enumerate(plan.widgets):
        try:
            runnable.append((index, widget_plan, validate_and_limit_sql(widget_plan.sql)))
        except UnsafeQueryError as exc:
            errors.append(f"{widget_plan.title}: {_widget_error(exc)}")
    if not runnable:
        return [], errors

    timeout_ms = int(deadline.remaining() * 1000)
    executor = ThreadPoolExecutor(max_workers=min(len(runnable), 6), thread_name_prefix="widget")
    try:
        futures = {
            executor.submit(execute_widget_plan, widget_plan, safe_sql, timeout_ms=timeout_ms): (
                index,
                widget_plan,
            )
            for index, widget_plan, safe_sql in runnable
        }
        done, pending = wait(futures, timeout=deadline.remaining())
        for future in futures:
            index, widget_plan = futures[future]
            try:
                if future in pending:
                    raise TimeoutError
                results[index] = future.result()
            except Exception as exc:
                logger.warning("Widget %r failed: %r", widget_plan.title, exc)
                errors.append(f"{widget_plan.title}: {_widget_error(exc)}")
    finally:
        # Unfinished queries stop by themselves at their statement timeout.
        executor.shutdown(wait=False, cancel_futures=True)
    return [result for result in results if result is not None], errors


def run_copilot(prompt: str) -> CopilotResponse:
    settings = get_settings()
    deadline = Deadline(settings.copilot_timeout_seconds)
    mode = settings.copilot_mode
    if mode == "openai":
        try:
            plan = _openai_plan(prompt, timeout=deadline.remaining())
        except Exception as exc:
            logger.exception("OpenAI planner failed")
            raise CopilotUnavailableError("Copilot could not plan this dashboard right now. Please try again.") from exc
    else:
        plan = _demo_plan(prompt)

    if deadline.remaining() < MIN_STEP_SECONDS:
        raise CopilotUnavailableError("Copilot ran out of time. Please try a simpler question.")
    results, errors = _run_widgets(plan, deadline)

    if not results:
        detail = "; ".join(errors) or "No valid widgets were generated"
        raise CopilotError(detail)

    message = plan.message
    if mode == "openai" and deadline.remaining() >= MIN_STEP_SECONDS:
        try:
            message = _openai_insight(prompt, plan, results, timeout=deadline.remaining())
        except Exception:
            # The queried dashboard is still useful if the optional narrative
            # call fails or times out.
            logger.warning("OpenAI insight step failed", exc_info=True)
            message = plan.message
    if errors:
        message += _failed_widgets_note(prompt, len(errors))
    return CopilotResponse(
        title=plan.dashboard_title,
        message=message,
        mode=mode,
        widgets=results,
    )
