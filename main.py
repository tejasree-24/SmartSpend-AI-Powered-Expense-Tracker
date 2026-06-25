"""
main.py — FastAPI application entry point for SmartSpend.

Registers all API routes, mounts the static frontend, initialises the
database on startup, and configures CORS for local development.

Run with:
    uvicorn main:app --reload --port 8000
Then open http://localhost:8000 in your browser.
"""

import logging
import re
from contextlib import asynccontextmanager
from datetime import date, datetime
from typing import AsyncGenerator, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

import db
import ai_insights
from models import (
    BudgetCreate,
    BudgetOut,
    ExpenseCreate,
    ExpenseOut,
    InsightsResponse,
    SMSParseRequest,
    SMSParseResponse,
)

# ── Logging configuration ─────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


# ── Application lifespan (startup / shutdown hooks) ───────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Initialise the SQLite database before the server starts accepting requests.
    Nothing special is needed on shutdown for SQLite.
    """
    logger.info("SmartSpend starting — initialising database…")
    db.init_db()
    logger.info("Database ready. Server is up.")
    yield
    logger.info("SmartSpend shutting down.")


# ── FastAPI app instance ──────────────────────────────────────────────────────

app = FastAPI(
    title="SmartSpend — AI-Powered Expense Tracker",
    description=(
        "A portfolio-grade personal finance API with AI insights powered by Groq. "
        "Track expenses, set budgets, parse bank SMS, and get actionable spending advice."
    ),
    version="1.0.0",
    lifespan=lifespan,
)


# ── CORS middleware ───────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # Restrict to specific domains in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ══════════════════════════════════════════════════════════════════════════════
# EXPENSE ENDPOINTS
# ══════════════════════════════════════════════════════════════════════════════

@app.post(
    "/expenses",
    response_model=ExpenseOut,
    summary="Add a new expense",
    tags=["Expenses"],
)
def create_expense(payload: ExpenseCreate) -> dict:
    """
    Persist a new expense record to the database and return the saved row.

    Raises 422 (Unprocessable Entity) automatically if the request body
    fails Pydantic validation.
    """
    try:
        expense = db.add_expense(
            title=payload.title,
            amount=payload.amount,
            category=payload.category,
            expense_type=payload.type,
            expense_date=payload.date,
            note=payload.note,
        )
        logger.info("Created expense id=%s: %s ₹%.2f", expense["id"], payload.title, payload.amount)
        return expense
    except Exception as exc:
        logger.exception("Failed to create expense: %s", exc)
        raise HTTPException(status_code=500, detail=f"Could not save expense: {exc}")


@app.get(
    "/expenses",
    response_model=list[ExpenseOut],
    summary="List expenses (with optional filters)",
    tags=["Expenses"],
)
def read_expenses(
    category: Optional[str] = Query(default=None, description="Filter by category name."),
    month: Optional[str] = Query(default=None, description="Filter by month YYYY-MM."),
    type: Optional[str] = Query(default=None, description="Filter by 'need' or 'want'."),
) -> list[dict]:
    """
    Return all expenses, optionally filtered by category, month and/or type.

    All filter parameters are optional and combinable.
    """
    try:
        expenses = db.list_expenses(
            category=category,
            month=month,
            expense_type=type,
        )
        return expenses
    except Exception as exc:
        logger.exception("Failed to list expenses: %s", exc)
        raise HTTPException(status_code=500, detail=f"Could not retrieve expenses: {exc}")


@app.delete(
    "/expenses/{expense_id}",
    summary="Delete an expense by ID",
    tags=["Expenses"],
)
def remove_expense(expense_id: int) -> JSONResponse:
    """
    Hard-delete an expense row by its primary key.

    Returns 404 if no expense with the given id exists.
    """
    try:
        deleted = db.delete_expense(expense_id)
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Expense {expense_id} not found.")
        logger.info("Deleted expense id=%s.", expense_id)
        return JSONResponse(content={"message": f"Expense {expense_id} deleted successfully."})
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to delete expense %s: %s", expense_id, exc)
        raise HTTPException(status_code=500, detail=f"Could not delete expense: {exc}")


# ══════════════════════════════════════════════════════════════════════════════
# STATS ENDPOINT
# ══════════════════════════════════════════════════════════════════════════════

@app.get(
    "/stats",
    summary="Get dashboard statistics for the current month",
    tags=["Stats"],
)
def get_stats() -> dict:
    """
    Return a comprehensive statistics summary for the current calendar month:

    - total_this_month  : Total INR spent
    - by_category       : Dict of category → total
    - needs_total       : Total classified as 'need'
    - wants_total       : Total classified as 'want'
    - daily_spending    : List of {date, amount} for the last 30 days
    - top_categories    : Top 3 spending categories
    - budget_status     : Per-category budget progress (spent, limit, %)
    """
    try:
        return db.get_stats()
    except Exception as exc:
        logger.exception("Failed to compute stats: %s", exc)
        raise HTTPException(status_code=500, detail=f"Could not compute statistics: {exc}")


# ══════════════════════════════════════════════════════════════════════════════
# BUDGET ENDPOINTS
# ══════════════════════════════════════════════════════════════════════════════

@app.post(
    "/budgets",
    response_model=BudgetOut,
    summary="Set or update a monthly budget for a category",
    tags=["Budgets"],
)
def set_budget(payload: BudgetCreate) -> dict:
    """
    Create a monthly budget for a category, or update the limit if one
    already exists for that (category, month) pair.
    """
    try:
        budget = db.upsert_budget(
            category=payload.category,
            monthly_limit=payload.monthly_limit,
            month=payload.month,
        )
        logger.info(
            "Upserted budget: %s / %s → ₹%.2f",
            payload.category,
            payload.month,
            payload.monthly_limit,
        )
        return budget
    except Exception as exc:
        logger.exception("Failed to upsert budget: %s", exc)
        raise HTTPException(status_code=500, detail=f"Could not save budget: {exc}")


@app.get(
    "/budgets",
    response_model=list[BudgetOut],
    summary="Get all budgets for the current month",
    tags=["Budgets"],
)
def get_budgets(
    month: Optional[str] = Query(
        default=None,
        description="Month in YYYY-MM format. Defaults to current month.",
    )
) -> list[dict]:
    """
    Return all budget rows for the specified month (defaults to current month).
    """
    try:
        target_month = month or datetime.now().strftime("%Y-%m")
        return db.list_budgets(target_month)
    except Exception as exc:
        logger.exception("Failed to list budgets: %s", exc)
        raise HTTPException(status_code=500, detail=f"Could not retrieve budgets: {exc}")


# ══════════════════════════════════════════════════════════════════════════════
# SMS PARSE ENDPOINT
# ══════════════════════════════════════════════════════════════════════════════

# Pre-compiled regex patterns for common Indian bank debit SMS formats.
# Each pattern captures a named group `amount` (and optionally `bank`).
_SMS_PATTERNS: list[tuple[str, re.Pattern]] = [
    # SBI: "INR 500.00 debited from your SBI account"
    (
        "SBI",
        re.compile(
            r"INR\s+(?P<amount>[\d,]+(?:\.\d{1,2})?)\s+debited\s+from\s+your\s+SBI",
            re.IGNORECASE,
        ),
    ),
    # HDFC: "Rs.1,200 has been debited from HDFC Bank AC"
    (
        "HDFC",
        re.compile(
            r"Rs\.?\s*(?P<amount>[\d,]+(?:\.\d{1,2})?)\s+has\s+been\s+debited\s+from\s+HDFC",
            re.IGNORECASE,
        ),
    ),
    # ICICI: "Your ICICI Bank account has been debited with INR 750"
    (
        "ICICI",
        re.compile(
            r"ICICI\s+Bank\s+account\s+has\s+been\s+debited\s+with\s+INR\s+(?P<amount>[\d,]+(?:\.\d{1,2})?)",
            re.IGNORECASE,
        ),
    ),
    # Axis: "Axis Bank: INR 300.00 debited"
    (
        "Axis",
        re.compile(
            r"Axis\s+Bank[:\s]+INR\s+(?P<amount>[\d,]+(?:\.\d{1,2})?)\s+debited",
            re.IGNORECASE,
        ),
    ),
    # Kotak: "Kotak Bank: INR 800.00 debited" / "debited INR 800 Kotak"
    (
        "Kotak",
        re.compile(
            r"Kotak\b.{0,40}INR\s+(?P<amount>[\d,]+(?:\.\d{1,2})?)\s+debited"
            r"|debited\s+INR\s+(?P<amount2>[\d,]+(?:\.\d{1,2})?).{0,20}Kotak",
            re.IGNORECASE,
        ),
    ),
    # Generic fallback: "debited INR 500" / "debit of INR 500" / "Rs 500 debited"
    (
        "Unknown",
        re.compile(
            r"(?:debited|debit(?:ed)?\s+of)\s+(?:INR|Rs\.?)\s*(?P<amount>[\d,]+(?:\.\d{1,2})?)"
            r"|(?:INR|Rs\.?)\s*(?P<amount2>[\d,]+(?:\.\d{1,2})?)\s+(?:debited|debit)",
            re.IGNORECASE,
        ),
    ),
]


def _parse_sms(sms_text: str) -> tuple[Optional[float], Optional[str]]:
    """
    Try each bank-specific regex pattern in order and return (amount, bank).

    The amount string is cleaned of commas before converting to float.
    Returns (None, None) if no pattern matches.
    """
    for bank_name, pattern in _SMS_PATTERNS:
        match = pattern.search(sms_text)
        if match:
            # Some patterns use named groups 'amount' or 'amount2' as fallback
            raw_amount = match.group("amount") if match.group("amount") else None
            if raw_amount is None:
                try:
                    raw_amount = match.group("amount2")
                except IndexError:
                    raw_amount = None

            if raw_amount:
                amount = float(raw_amount.replace(",", ""))
                # Override with more specific bank if detected in text
                detected_bank = bank_name
                for known_bank in ("SBI", "HDFC", "ICICI", "Axis", "Kotak"):
                    if known_bank.lower() in sms_text.lower():
                        detected_bank = known_bank
                        break
                return amount, detected_bank

    return None, None


@app.post(
    "/sms-parse",
    response_model=SMSParseResponse,
    summary="Parse an Indian bank debit SMS to extract transaction details",
    tags=["Utilities"],
)
def parse_sms(payload: SMSParseRequest) -> dict:
    """
    Accept raw bank SMS text and extract the debit amount and bank name using
    a set of bank-specific regex patterns.

    Handles SBI, HDFC, ICICI, Axis, and Kotak SMS formats, plus a generic
    fallback pattern.

    Returns today's date as the transaction date (the date is rarely reliably
    present in SMS text in a consistent format across all banks).
    """
    amount, bank = _parse_sms(payload.sms_text)

    return {
        "amount": amount,
        "bank": bank,
        "date": date.today().isoformat(),
        "raw_text": payload.sms_text,
    }


# ══════════════════════════════════════════════════════════════════════════════
# AI INSIGHTS ENDPOINT
# ══════════════════════════════════════════════════════════════════════════════

@app.post(
    "/ai-insights",
    response_model=InsightsResponse,
    summary="Generate AI spending insights for the current month",
    tags=["AI"],
)
def get_insights() -> dict:
    """
    Fetch this month's statistics, build a prompt, call the Groq API, and
    return plain-text AI-generated insights.

    Requires GROQ_API_KEY environment variable. If not set, a helpful error
    message is returned rather than raising an HTTP exception.
    """
    try:
        stats = db.get_stats()
        current_month = datetime.now().strftime("%Y-%m")
        insights_text = ai_insights.get_ai_insights(stats, current_month)
        return {"insights": insights_text, "month": current_month}
    except Exception as exc:
        logger.exception("Failed to generate AI insights: %s", exc)
        raise HTTPException(status_code=500, detail=f"Could not generate insights: {exc}")


# ══════════════════════════════════════════════════════════════════════════════
# STATIC FILES — must be mounted AFTER all API routes
# ══════════════════════════════════════════════════════════════════════════════

# Serve the single-page frontend at GET /
# StaticFiles with html=True makes index.html the default for "/"
app.mount("/", StaticFiles(directory="static", html=True), name="static")
