"""
models.py — Pydantic request/response schemas for SmartSpend.

All models include field-level validation and descriptive docstrings so that
the auto-generated OpenAPI docs at /docs are self-explanatory.
"""

from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


# ── Valid category values ─────────────────────────────────────────────────────
VALID_CATEGORIES = [
    "Food",
    "Transport",
    "Entertainment",
    "Education",
    "Health",
    "Shopping",
    "Other",
]


# ── Expense models ────────────────────────────────────────────────────────────

class ExpenseCreate(BaseModel):
    """Request body for POST /expenses — create a new expense."""

    title: str = Field(
        ...,
        min_length=1,
        max_length=200,
        description="Short description, e.g. 'Lunch at canteen'.",
        examples=["Lunch at canteen"],
    )
    amount: float = Field(
        ...,
        gt=0,
        description="Positive amount in INR.",
        examples=[150.00],
    )
    category: str = Field(
        ...,
        description=f"One of: {', '.join(VALID_CATEGORIES)}.",
        examples=["Food"],
    )
    type: Literal["need", "want"] = Field(
        ...,
        description="Classify as 'need' (essential) or 'want' (discretionary).",
        examples=["need"],
    )
    date: str = Field(
        ...,
        description="ISO date string YYYY-MM-DD.",
        examples=["2026-06-25"],
    )
    note: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Optional extra context.",
    )

    @field_validator("category")
    @classmethod
    def validate_category(cls, v: str) -> str:
        """Ensure category is one of the seven predefined options."""
        if v not in VALID_CATEGORIES:
            raise ValueError(
                f"Invalid category '{v}'. Must be one of: {', '.join(VALID_CATEGORIES)}."
            )
        return v

    @field_validator("date")
    @classmethod
    def validate_date(cls, v: str) -> str:
        """Ensure date is parseable as YYYY-MM-DD."""
        try:
            date.fromisoformat(v)
        except ValueError:
            raise ValueError("date must be in YYYY-MM-DD format.")
        return v


class ExpenseOut(BaseModel):
    """Response schema for a single expense record."""

    id: int
    title: str
    amount: float
    category: str
    type: str
    date: str
    note: Optional[str]
    created_at: str


# ── Budget models ─────────────────────────────────────────────────────────────

class BudgetCreate(BaseModel):
    """Request body for POST /budgets — set a monthly budget for a category."""

    category: str = Field(
        ...,
        description=f"One of: {', '.join(VALID_CATEGORIES)}.",
        examples=["Food"],
    )
    monthly_limit: float = Field(
        ...,
        gt=0,
        description="Maximum INR spend for the chosen category in the given month.",
        examples=[5000.00],
    )
    month: str = Field(
        ...,
        description="Target month in YYYY-MM format.",
        examples=["2026-06"],
    )

    @field_validator("category")
    @classmethod
    def validate_category(cls, v: str) -> str:
        """Ensure category is one of the seven predefined options."""
        if v not in VALID_CATEGORIES:
            raise ValueError(
                f"Invalid category '{v}'. Must be one of: {', '.join(VALID_CATEGORIES)}."
            )
        return v

    @field_validator("month")
    @classmethod
    def validate_month(cls, v: str) -> str:
        """Ensure month is in YYYY-MM format."""
        try:
            year, mon = v.split("-")
            if not (1 <= int(mon) <= 12 and len(year) == 4):
                raise ValueError()
        except Exception:
            raise ValueError("month must be in YYYY-MM format, e.g. '2026-06'.")
        return v


class BudgetOut(BaseModel):
    """Response schema for a budget record."""

    id: int
    category: str
    monthly_limit: float
    month: str


# ── SMS Parse models ──────────────────────────────────────────────────────────

class SMSParseRequest(BaseModel):
    """Request body for POST /sms-parse."""

    sms_text: str = Field(
        ...,
        min_length=5,
        description="Raw bank SMS text to parse.",
        examples=["INR 500.00 debited from your SBI account on 25-06-2026"],
    )


class SMSParseResponse(BaseModel):
    """Response from POST /sms-parse containing extracted fields."""

    amount: Optional[float] = Field(None, description="Extracted transaction amount in INR.")
    bank: Optional[str] = Field(None, description="Detected bank name.")
    date: str = Field(..., description="Transaction date (today if not found in SMS).")
    raw_text: str = Field(..., description="Original SMS text for reference.")


# ── AI Insights models ────────────────────────────────────────────────────────

class InsightsResponse(BaseModel):
    """Response from POST /ai-insights."""

    insights: str = Field(..., description="AI-generated spending analysis plain text.")
    month: str = Field(..., description="Month the insights are based on.")
