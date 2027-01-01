import sqlite3
import time
import sqlglot
from sqlglot import exp
# Table Allowlist was already made see backend/scripts/seed.py
class SecurityViolation(Exception):
    pass
ALLOWED_COLUMNS = {
    "id",
    "name",
    "cost_center",
    "category",
    "department_id",
    "month",
    "budget_usd_cents",
    "vendor_id",
    "expense_date",
    "amount_usd_cents",
    "currency",
    "status"
}

def validate_sql(sql: str) -> str:
    try:
        statements = sqlglot.parse(sql, read="sqlite")
    except sqlglot.errors.ParseError:
        raise SecurityViolation("Invalid SQL syntax")

    if len(statements) != 1 or statements[0] is None:
        raise SecurityViolation("Only one SQL statement is allowed")

    statement = statements[0]

    if not isinstance(statement, exp.Select):
        raise SecurityViolation("Only SELECT queries are allowed")

    forbidden = (
        exp.Insert,
        exp.Update,
        exp.Delete,
        exp.Drop,
        exp.Create,
        exp.Alter,
        exp.Command,
    )

    for node in statement.walk():
        if isinstance(node, forbidden):
            raise SecurityViolation("Unsafe SQL operation detected")

    for table in statement.find_all(exp.Table):
        if table.name.lower() == "users_internal":
            raise SecurityViolation("Access to users_internal is forbidden")

    for column in statement.find_all(exp.Column):
        column_name = column.name.lower()
        if column_name not in ALLOWED_COLUMNS:
            raise SecurityViolation("Sensitive column access denied")

    limit = statement.args.get("limit")

    if limit is None:
        statement = statement.limit(501)
    else:
        try:
            limit_value = int(limit.expression.name)
        except (ValueError, TypeError, AttributeError):
            raise SecurityViolation("Invalid LIMIT value")
        if limit_value > 500:
            statement = statement.limit(501)

    return statement.sql(dialect="sqlite")

def execute_safe_query(sql: str, db_path="analytics.db"):

    safe_sql = validate_sql(sql)

    connection = sqlite3.connect(
        f"file:{db_path}?mode=ro",
        uri=True
    )

    start_time = time.monotonic()

    def check_timeout():
        if time.monotonic() - start_time > 3:
            return 1
        return 0

    connection.set_progress_handler(check_timeout, 1000)

    try:
        cursor = connection.execute(safe_sql)

        columns = [
            description[0]
            for description in cursor.description
        ]

        rows = cursor.fetchmany(501)

        truncated = len(rows) > 500

        return {
            "columns": columns,
            "rows": rows[:500],
            "truncated": truncated,
            "sql": safe_sql,
        }

    finally:
        connection.close()