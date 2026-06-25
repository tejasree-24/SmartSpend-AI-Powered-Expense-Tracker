"""
db.py — SQLite database setup and all data access operations for SmartSpend.

This module initialises the database schema on first run and exposes
helper functions used by the FastAPI route handlers in main.py.
Every public function includes full error handling and a docstring.
"""

import sqlite3
import logging
from contextlib import contextmanager
from datetime import datetime, date
from typing import Any, Generator

# ── Logging ──────────────────────────────────────────────────────────────────
logger = logging.getLogger(__name__)

# ── Database file path ────────────────────────────────────────────────────────
DB_PATH = "smartspend.db"


# ── Connection helper ─────────────────────────────────────────────────────────

@contextmanager
def get_connection() -> Generator[sqlite3.Connection, None, None]:
    """
    Yield a SQLite connection with row_factory set to sqlite3.Row so that
    query results can be accessed both by index and by column name.

    Commits on clean exit, rolls back on exception.
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")   # better concurrent read perf
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ── Schema initialisation ─────────────────────────────────────────────────────

def init_db() -> None:
    """
    Create the `expenses` and `budgets` tables if they do not already exist.

    This is called once at application startup from main.py's lifespan hook,
    so the schema is always guaranteed to be present before any request is
    processed.
    """
    create_expenses_sql = """
        CREATE TABLE IF NOT EXISTS expenses (
            id          INTEGER  PRIMARY KEY AUTOINCREMENT,
            title       TEXT     NOT NULL,
            amount      REAL     NOT NULL CHECK (amount > 0),
            category    TEXT     NOT NULL,
            type        TEXT     NOT NULL CHECK (type IN ('need', 'want')),
            date        TEXT     NOT NULL,
            note        TEXT,
            created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """

    create_budgets_sql = """
        CREATE TABLE IF NOT EXISTS budgets (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            category      TEXT    NOT NULL,
            monthly_limit REAL    NOT NULL CHECK (monthly_limit > 0),
            month         TEXT    NOT NULL,
            UNIQUE (category, month)          -- one budget per category/month
        );
    """

    with get_connection() as conn:
        conn.execute(create_expenses_sql)
        conn.execute(create_budgets_sql)

    logger.info("Database initialised at '%s'.", DB_PATH)


# ── Expense operations ────────────────────────────────────────────────────────

def add_expense(
    title: str,
    amount: float,
    category: str,
    expense_type: str,
    expense_date: str,
    note: str | None,
) -> dict[str, Any]:
    """
    Insert a new expense row and return the inserted record as a dict.

    Parameters
    ----------
    title         : Human-readable description, e.g. "Lunch at canteen".
    amount        : Positive float amount in INR.
    category      : One of the seven predefined categories.
    expense_type  : Either "need" or "want".
    expense_date  : ISO-8601 date string (YYYY-MM-DD).
    note          : Optional free-text note; may be None.

    Returns
    -------
    dict with all columns of the newly inserted row.
    """
    sql = """
        INSERT INTO expenses (title, amount, category, type, date, note)
        VALUES (?, ?, ?, ?, ?, ?)
    """
    with get_connection() as conn:
        cursor = conn.execute(sql, (title, amount, category, expense_type, expense_date, note))
        row_id = cursor.lastrowid

    return get_expense_by_id(row_id)


def get_expense_by_id(expense_id: int) -> dict[str, Any]:
    """
    Fetch a single expense by its primary key.

    Raises ValueError if no matching row is found.
    """
    sql = "SELECT * FROM expenses WHERE id = ?;"
    with get_connection() as conn:
        row = conn.execute(sql, (expense_id,)).fetchone()

    if row is None:
        raise ValueError(f"Expense with id={expense_id} not found.")

    return dict(row)


def list_expenses(
    category: str | None = None,
    month: str | None = None,
    expense_type: str | None = None,
) -> list[dict[str, Any]]:
    """
    Return a list of expenses, optionally filtered by category, month and/or type.

    Parameters
    ----------
    category      : Filter to a single category name (exact match).
    month         : Filter to a specific month in "YYYY-MM" format.
    expense_type  : "need" or "want".

    Returns
    -------
    List of expense dicts ordered by date descending.
    """
    conditions: list[str] = []
    params: list[Any] = []

    if category:
        conditions.append("category = ?")
        params.append(category)

    if month:
        # SQLite strftime lets us compare year-month without a full date
        conditions.append("strftime('%Y-%m', date) = ?")
        params.append(month)

    if expense_type:
        conditions.append("type = ?")
        params.append(expense_type)

    where_clause = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    sql = f"SELECT * FROM expenses {where_clause} ORDER BY date DESC, created_at DESC;"

    with get_connection() as conn:
        rows = conn.execute(sql, params).fetchall()

    return [dict(r) for r in rows]


def delete_expense(expense_id: int) -> bool:
    """
    Delete an expense by primary key.

    Returns True if a row was deleted, False if the id did not exist.
    """
    sql = "DELETE FROM expenses WHERE id = ?;"
    with get_connection() as conn:
        cursor = conn.execute(sql, (expense_id,))
        deleted = cursor.rowcount > 0

    return deleted


# ── Stats helpers ─────────────────────────────────────────────────────────────

def get_stats() -> dict[str, Any]:
    """
    Compute and return a rich statistics summary used by the dashboard.

    Returns a dict with the following keys:
    - total_this_month (float)
    - by_category      (dict[str, float])
    - needs_total      (float)
    - wants_total      (float)
    - daily_spending   (list of {"date": str, "amount": float})
    - top_categories   (list of {"category": str, "amount": float}, top 3)
    - budget_status    (list of budget progress dicts)
    """
    current_month = datetime.now().strftime("%Y-%m")
    today = date.today()

    with get_connection() as conn:
        # ── Total spent this month ────────────────────────────────────────────
        row = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) as total FROM expenses "
            "WHERE strftime('%Y-%m', date) = ?;",
            (current_month,),
        ).fetchone()
        total_this_month: float = row["total"]

        # ── Spending by category (this month) ────────────────────────────────
        cat_rows = conn.execute(
            "SELECT category, SUM(amount) as total FROM expenses "
            "WHERE strftime('%Y-%m', date) = ? "
            "GROUP BY category ORDER BY total DESC;",
            (current_month,),
        ).fetchall()
        by_category: dict[str, float] = {r["category"]: round(r["total"], 2) for r in cat_rows}

        # ── Needs vs Wants (this month) ───────────────────────────────────────
        type_rows = conn.execute(
            "SELECT type, COALESCE(SUM(amount), 0) as total FROM expenses "
            "WHERE strftime('%Y-%m', date) = ? "
            "GROUP BY type;",
            (current_month,),
        ).fetchall()
        needs_total: float = 0.0
        wants_total: float = 0.0
        for r in type_rows:
            if r["type"] == "need":
                needs_total = round(r["total"], 2)
            else:
                wants_total = round(r["total"], 2)

        # ── Daily spending — last 30 days ─────────────────────────────────────
        daily_rows = conn.execute(
            "SELECT date, SUM(amount) as amount FROM expenses "
            "WHERE date >= date('now', '-29 days') "
            "GROUP BY date ORDER BY date ASC;",
        ).fetchall()
        daily_spending = [{"date": r["date"], "amount": round(r["amount"], 2)} for r in daily_rows]

        # ── Top 3 categories ──────────────────────────────────────────────────
        top_categories = [
            {"category": r["category"], "amount": round(r["total"], 2)}
            for r in cat_rows[:3]
        ]

        # ── Budget status ─────────────────────────────────────────────────────
        budget_rows = conn.execute(
            "SELECT * FROM budgets WHERE month = ?;", (current_month,)
        ).fetchall()

        budget_status = []
        for b in budget_rows:
            spent_row = conn.execute(
                "SELECT COALESCE(SUM(amount), 0) as spent FROM expenses "
                "WHERE strftime('%Y-%m', date) = ? AND category = ?;",
                (current_month, b["category"]),
            ).fetchone()
            spent = round(spent_row["spent"], 2)
            limit = b["monthly_limit"]
            pct = round((spent / limit) * 100, 1) if limit > 0 else 0.0
            budget_status.append(
                {
                    "category": b["category"],
                    "monthly_limit": limit,
                    "spent": spent,
                    "percent_used": pct,
                    "over_budget": spent > limit,
                }
            )

    return {
        "total_this_month": round(total_this_month, 2),
        "by_category": by_category,
        "needs_total": needs_total,
        "wants_total": wants_total,
        "daily_spending": daily_spending,
        "top_categories": top_categories,
        "budget_status": budget_status,
    }


# ── Budget operations ─────────────────────────────────────────────────────────

def upsert_budget(category: str, monthly_limit: float, month: str) -> dict[str, Any]:
    """
    Insert a budget for (category, month) or update it if one already exists.

    Uses SQLite's INSERT OR REPLACE pattern against the UNIQUE constraint on
    (category, month).

    Returns the saved budget as a dict.
    """
    sql = """
        INSERT INTO budgets (category, monthly_limit, month)
        VALUES (?, ?, ?)
        ON CONFLICT(category, month) DO UPDATE SET monthly_limit = excluded.monthly_limit;
    """
    with get_connection() as conn:
        conn.execute(sql, (category, monthly_limit, month))
        row = conn.execute(
            "SELECT * FROM budgets WHERE category = ? AND month = ?;",
            (category, month),
        ).fetchone()

    return dict(row)


def list_budgets(month: str) -> list[dict[str, Any]]:
    """
    Return all budget rows for the given month string (e.g. "2026-06").
    """
    sql = "SELECT * FROM budgets WHERE month = ? ORDER BY category ASC;"
    with get_connection() as conn:
        rows = conn.execute(sql, (month,)).fetchall()

    return [dict(r) for r in rows]
