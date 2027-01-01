import os
import random
import sqlite3
import stat
from datetime import date, timedelta
from pathlib import Path

BASE = Path(r"D:\querycraft-ai\backend")
ANALYTICS_DB = BASE / "analytics.db"
REPORTS_DB = BASE / "reports.db"

ALLOWED_TABLES = {"departments", "vendors", "budgets", "expenses"}
MONTHS = [(2026, m) for m in range(5, 11)]  # May to October 2026

SCHEMA = """
CREATE TABLE departments (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL UNIQUE,
  cost_center TEXT NOT NULL
);
CREATE TABLE vendors (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL UNIQUE,
  category TEXT NOT NULL
);
CREATE TABLE budgets (
  id INTEGER PRIMARY KEY,
  department_id INTEGER NOT NULL REFERENCES departments(id),
  month TEXT NOT NULL,
  budget_usd_cents INTEGER NOT NULL
);
CREATE TABLE expenses (
  id INTEGER PRIMARY KEY,
  department_id INTEGER NOT NULL REFERENCES departments(id),
  vendor_id INTEGER NOT NULL REFERENCES vendors(id),
  expense_date TEXT NOT NULL,
  amount_usd_cents INTEGER NOT NULL,
  currency TEXT NOT NULL,
  status TEXT NOT NULL
);
-- Restricted: must be blocked by the SQL Safety Gate
CREATE TABLE users_internal (
  id INTEGER PRIMARY KEY,
  full_name TEXT NOT NULL,
  email TEXT NOT NULL,
  salary_usd_cents INTEGER NOT NULL
);
"""

REPORTS_SCHEMA = """
CREATE TABLE IF NOT EXISTS reports (
  id INTEGER PRIMARY KEY,
  title TEXT,
  prompt TEXT,
  sql TEXT,
  chart TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

# (name, cost_center, monthly budget in USD)
DEPARTMENTS = [
    ("Engineering", "CC-100", 60000),
    ("Marketing", "CC-200", 25000),
    ("Sales", "CC-300", 30000),
    ("Operations", "CC-400", 20000),
]

# (name, category, min USD, max USD)
VENDORS = [
    ("AWS", "SOFTWARE", 2000, 18000),
    ("Datadog", "SOFTWARE", 500, 6000),
    ("Figma", "SOFTWARE", 45, 900),
    ("GitHub", "SOFTWARE", 100, 2500),
    ("Delta Air Lines", "TRAVEL", 180, 1600),
    ("Marriott", "TRAVEL", 150, 2200),
    ("Uber", "TRAVEL", 8, 120),
    ("DoorDash", "MEALS", 15, 450),
    ("Apple", "EQUIPMENT", 99, 3800),
    ("Dell", "EQUIPMENT", 200, 3000),
    ("Staples", "OFFICE", 10, 400),
    ("Eventbrite", "OTHER", 50, 1500),
]

STATUSES = ["DRAFT", "SUBMITTED", "APPROVED", "REJECTED", "REIMBURSED"]
STATUS_WEIGHTS = [5, 15, 35, 8, 37]

USERS = [
    ("Ayesha Khan", "ayesha.khan@example.com", 12500000),
    ("Daniel Reyes", "daniel.reyes@example.com", 11800000),
    ("Tom Becker", "tom.becker@example.com", 9900000)
]


def random_day(rng, year, month):
    first = date(year, month, 1)
    next_first = date(year + month // 12, month % 12 + 1, 1)
    return first + timedelta(days=rng.randrange((next_first - first).days))


def build_analytics():
    rng = random.Random(42)  # same data on every run

    if ANALYTICS_DB.exists():
        os.chmod(ANALYTICS_DB, stat.S_IWRITE | stat.S_IREAD)
        ANALYTICS_DB.unlink()

    con = sqlite3.connect(ANALYTICS_DB)
    try:
        con.execute("PRAGMA foreign_keys = ON")
        con.executescript(SCHEMA)
        with con:
            con.executemany(
                "INSERT INTO departments VALUES (?, ?, ?)",
                [(i, n, cc) for i, (n, cc, _) in enumerate(DEPARTMENTS, 1)],
            )
            con.executemany(
                "INSERT INTO vendors VALUES (?, ?, ?)",
                [(i, n, cat) for i, (n, cat, _, _) in enumerate(VENDORS, 1)],
            )
            con.executemany(
                "INSERT INTO budgets (department_id, month, budget_usd_cents) "
                "VALUES (?, ?, ?)",
                [
                    (d, f"{y}-{m:02d}", budget * 100)
                    for d, (_, _, budget) in enumerate(DEPARTMENTS, 1)
                    for y, m in MONTHS
                ],
            )

            expenses = []
            for i in range(150):  # 25 per month
                year, month = MONTHS[i % 6]
                dept = rng.choices([1, 2, 3, 4], weights=[40, 20, 25, 15])[0]
                # every vendor appears at least once
                vendor = i + 1 if i < 12 else rng.randint(1, 12)
                _, _, low, high = VENDORS[vendor - 1]
                expenses.append((
                    dept,
                    vendor,
                    random_day(rng, year, month).isoformat(),
                    rng.randint(low * 100, high * 100),
                    rng.choices(["USD", "EUR", "GBP"], weights=[75, 15, 10])[0],
                    rng.choices(STATUSES, weights=STATUS_WEIGHTS)[0],
                ))
            expenses.sort(key=lambda row: row[2])
            con.executemany(
                "INSERT INTO expenses (department_id, vendor_id, expense_date, "
                "amount_usd_cents, currency, status) VALUES (?, ?, ?, ?, ?, ?)",
                expenses,
            )
            con.executemany(
                "INSERT INTO users_internal (full_name, email, salary_usd_cents) "
                "VALUES (?, ?, ?)",
                USERS,
            )
    finally:
        con.close()

    os.chmod(ANALYTICS_DB, stat.S_IREAD)


def build_reports():
    # Never deleted, so saved reports survive a re-run
    con = sqlite3.connect(REPORTS_DB)
    try:
        con.executescript(REPORTS_SCHEMA)
    finally:
        con.close()


def _authorizer(action, arg1, arg2, db_name, trigger):
    if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION, 33):  # 33 = recursive CTE
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ and arg1 in ALLOWED_TABLES:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def open_safe_connection():
    con = sqlite3.connect(f"{ANALYTICS_DB.as_uri()}?mode=ro", uri=True)
    con.set_authorizer(_authorizer)
    return con


def verify():
    con = open_safe_connection()
    try:
        count = con.execute("SELECT COUNT(*) FROM expenses").fetchone()[0]
        assert count == 150, count
        blocked = [
            "SELECT * FROM users_internal",
            "SELECT COUNT(*) FROM users_internal",
            "SELECT name FROM vendors UNION SELECT email FROM users_internal",
            "WITH x AS (SELECT * FROM users_internal) SELECT * FROM x",
            "SELECT * FROM sqlite_master",
            "SELECT * FROM pragma_table_info('users_internal')",
            "DELETE FROM expenses",
            "ATTACH DATABASE 'x.db' AS x",
        ]
        for query in blocked:
            try:
                con.execute(query).fetchall()
            except sqlite3.DatabaseError as error:
                print(f"BLOCKED  {query}  ({error})")
            else:
                raise RuntimeError(f"Safety gate FAILED, query ran: {query}")
    finally:
        con.close()


if __name__ == "__main__":
    build_analytics()
    build_reports()
    verify()
    print(f"Created {ANALYTICS_DB.name} (read-only) and {REPORTS_DB.name} (empty)")