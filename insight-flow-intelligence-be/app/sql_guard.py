"""Validation for SQL written by the Copilot planner.

The planner is an LLM, so every statement is treated as untrusted input. The
guard parses the statement and only accepts a single read-only SELECT (or
WITH ... SELECT) over the analytics tables. It is one layer of defence: the
database layer also runs every query inside a READ ONLY transaction with a
statement timeout and a row cap.
"""

from sqlglot import exp, parse
from sqlglot.errors import OptimizeError, ParseError
from sqlglot.optimizer.normalize_identifiers import normalize_identifiers
from sqlglot.optimizer.scope import traverse_scope

from .config import get_settings

ALLOWED_TABLES = frozenset(
    {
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
    }
)

ALLOWED_SCHEMAS = frozenset({"", "public"})

# Functions sqlglot does not model as a typed expression come through as
# ``exp.Anonymous``. Only these well-known, side-effect free PostgreSQL
# functions may be used that way.
ALLOWED_ANONYMOUS_FUNCTIONS = frozenset(
    {
        "age",
        "btrim",
        "char_length",
        "date_part",
        "initcap",
        "justify_days",
        "make_date",
        "make_interval",
        "regexp_replace",
        "to_date",
        "to_number",
        "width_bucket",
    }
)

# Never allowed, whatever sqlglot calls them: server administration, file and
# large-object access, configuration, sleeping and remote connections, and
# functions that can blow up a result to gigabytes from a tiny query.
FORBIDDEN_FUNCTION_PREFIXES = (
    "repeat",
    "lpad",
    "rpad",
    "pad",
    "generate_series",
    "explodinggenerateseries",
    "exploding_generate_series",
    "array_fill",
    "pg_",
    "lo_",
    "dblink",
    "set_config",
    "current_setting",
    "query_to_xml",
    "table_to_xml",
    "cursor_to_xml",
    "database_to_xml",
    "schema_to_xml",
    "txid_",
    "inet_",
    "version",
)


def _node_classes(*names: str) -> tuple[type, ...]:
    return tuple(getattr(exp, name) for name in names if hasattr(exp, name))


FORBIDDEN_NODES = _node_classes(
    "Insert",
    "Update",
    "Delete",
    "Merge",
    "Drop",
    "Create",
    "Alter",
    "TruncateTable",
    "Copy",
    "Command",
    "Set",
    "Grant",
    "Into",
    "Lock",
    "Transaction",
    "Commit",
    "Rollback",
    "Use",
    "Pragma",
    "LoadData",
)


class UnsafeQueryError(ValueError):
    pass


def _function_name(node: exp.Func) -> str:
    if isinstance(node, exp.Anonymous):
        return str(node.name).lower()
    return node.sql_name().lower()


def _check_functions(expression: exp.Expression) -> None:
    for node in expression.find_all(exp.Func):
        name = _function_name(node)
        if name.startswith(FORBIDDEN_FUNCTION_PREFIXES):
            raise UnsafeQueryError(f"Function is not allowed: {name}")
        if isinstance(node, exp.Anonymous) and name not in ALLOWED_ANONYMOUS_FUNCTIONS:
            raise UnsafeQueryError(f"Function is not allowed: {name}")


def _check_tables(expression: exp.Expression) -> None:
    """Every table read anywhere must be one of the analytics tables.

    Names are resolved per scope, the way PostgreSQL does it, so a CTE named
    after a system table (``WITH pg_settings AS (...)``) cannot hide a real
    reference to that table in its own body or in a sibling subquery.
    """

    for cte in expression.find_all(exp.CTE):
        if cte.alias_or_name.lower().startswith("pg_"):
            raise UnsafeQueryError("CTE names may not start with pg_")

    try:
        scopes = traverse_scope(expression)
    except OptimizeError as exc:
        raise UnsafeQueryError(f"Could not resolve the tables in the query: {exc}") from exc

    referenced_tables: set[str] = set()
    for scope in scopes:
        for source in scope.sources.values():
            if not isinstance(source, exp.Table):
                continue
            name = source.name
            if not name:
                raise UnsafeQueryError("Only analytics tables can be queried")
            if source.args.get("catalog") or source.db not in ALLOWED_SCHEMAS:
                raise UnsafeQueryError(f"Query references an unknown schema: {source.sql()}")
            referenced_tables.add(name)

    # Anything that looks like a table but was not resolved above (and any
    # system catalog name at all) is rejected outright.
    for table in expression.find_all(exp.Table):
        if not table.name or table.name.lower().startswith("pg_"):
            raise UnsafeQueryError(f"Query references unknown tables: {table.name or '?'}")

    unknown_tables = referenced_tables - ALLOWED_TABLES
    if unknown_tables:
        names = ", ".join(sorted(unknown_tables))
        raise UnsafeQueryError(f"Query references unknown tables: {names}")
    if not referenced_tables:
        raise UnsafeQueryError("The query must read from an analytics table")


def _apply_row_limit(expression: exp.Query, max_rows: int) -> exp.Query:
    limit = expression.args.get("limit")
    if limit is None:
        return expression.limit(max_rows)
    value = limit.expression
    if not (isinstance(value, exp.Literal) and value.is_int and int(value.this) <= max_rows):
        expression.set("limit", exp.Limit(expression=exp.Literal.number(max_rows)))
    return expression


def validate_and_limit_sql(sql: str) -> str:
    """Return a normalised, row-limited copy of ``sql`` or raise ``UnsafeQueryError``."""

    candidate = (sql or "").strip().rstrip(";").strip()
    if not candidate:
        raise UnsafeQueryError("The query is empty")

    try:
        statements = [statement for statement in parse(candidate, read="postgres") if statement]
    except ParseError as exc:
        raise UnsafeQueryError(f"Invalid PostgreSQL query: {exc}") from exc
    if len(statements) != 1:
        raise UnsafeQueryError("Only one SQL statement is allowed")
    expression = statements[0]

    if not isinstance(expression, (exp.Select, exp.Union)):
        raise UnsafeQueryError("The query must be a SELECT statement")
    if FORBIDDEN_NODES and expression.find(*FORBIDDEN_NODES) is not None:
        raise UnsafeQueryError("Only read-only SELECT queries are allowed")
    if any(select.args.get("locks") for select in expression.find_all(exp.Select)):
        raise UnsafeQueryError("Row locking clauses are not allowed")

    _check_functions(expression)
    # Unquoted names fold to lower case and quoted names keep their case,
    # exactly as PostgreSQL resolves them.
    _check_tables(normalize_identifiers(expression.copy(), dialect="postgres"))

    expression = _apply_row_limit(expression, get_settings().max_query_rows)
    return expression.sql(dialect="postgres")
