"""
ai_insights.py — Groq API integration for AI-powered spending analysis.

This module builds a structured spending summary prompt and queries the
Groq API (llama3-8b-8192) to produce actionable personal-finance insights.

The GROQ_API_KEY must be set as an environment variable before the server
starts. If it is absent, a helpful error message is returned instead of
crashing the server.
"""

import logging
import os
from typing import Any

logger = logging.getLogger(__name__)


def _build_prompt(stats: dict[str, Any], month: str) -> str:
    """
    Construct a structured prompt string from the stats dict.

    The prompt is formatted so that the LLM receives concrete numbers and
    responds with specific, data-driven advice rather than generic tips.

    Parameters
    ----------
    stats : Output from db.get_stats() — must contain total_this_month,
            by_category, needs_total, wants_total, top_categories,
            budget_status.
    month : Month string e.g. "2026-06" for context.

    Returns
    -------
    A fully formatted prompt string ready to send to the model.
    """
    # ── Format category breakdown ─────────────────────────────────────────────
    category_lines = "\n".join(
        f"  - {cat}: ₹{amt:,.2f}"
        for cat, amt in stats.get("by_category", {}).items()
    )
    if not category_lines:
        category_lines = "  - No spending recorded yet."

    # ── Format budget status ──────────────────────────────────────────────────
    budget_lines = "\n".join(
        f"  - {b['category']}: spent ₹{b['spent']:,.2f} of ₹{b['monthly_limit']:,.2f} "
        f"({b['percent_used']}% used{'  ⚠️ OVER BUDGET' if b['over_budget'] else ''})"
        for b in stats.get("budget_status", [])
    )
    if not budget_lines:
        budget_lines = "  - No budgets set."

    # ── Format top categories ─────────────────────────────────────────────────
    top_lines = "\n".join(
        f"  {i+1}. {t['category']} — ₹{t['amount']:,.2f}"
        for i, t in enumerate(stats.get("top_categories", []))
    )
    if not top_lines:
        top_lines = "  - Not enough data."

    total = stats.get("total_this_month", 0)
    needs = stats.get("needs_total", 0)
    wants = stats.get("wants_total", 0)
    wants_pct = round((wants / total) * 100, 1) if total > 0 else 0

    prompt = f"""You are SmartSpend AI, a personal finance advisor for Indian users.
Analyse the following expense data for {month} and provide concise, actionable insights.

=== SPENDING SUMMARY FOR {month} ===
Total spent this month : ₹{total:,.2f}
  → Needs (essentials) : ₹{needs:,.2f}
  → Wants (discretionary): ₹{wants:,.2f} ({wants_pct}% of total)

Spending by category:
{category_lines}

Top 3 categories:
{top_lines}

Budget tracking:
{budget_lines}

=== YOUR TASK ===
Please respond with EXACTLY these four sections (use the numbered headings):

1. OVERSPENDING ALERT
   Identify the top 1–2 areas where spending looks excessive or surprising. Be specific with ₹ amounts.

2. SAVING TIPS
   Give exactly 3 concrete, actionable saving tips tailored to this person's actual spending data.
   Each tip must reference a specific category and suggest a realistic monthly saving amount in ₹.

3. MONTH-END PREDICTION
   Based on the current spending pace, estimate total spend by month end.
   State clearly: "On track", "At risk of overspending", or "Already over budget".

4. NEEDS VS WANTS RATING
   Rate the needs/wants balance as: Good ✅ / Concerning ⚠️ / Bad ❌
   Explain your reasoning in 1–2 sentences.

Keep the entire response under 300 words. Use plain text, no markdown headers, no bullet symbols."""

    return prompt


def get_ai_insights(stats: dict[str, Any], month: str) -> str:
    """
    Call the Groq API and return AI-generated spending insights as plain text.

    If GROQ_API_KEY is not set or the API call fails, a descriptive error
    string is returned instead of raising an exception so the frontend always
    receives a readable response.

    Parameters
    ----------
    stats : Full stats dict from db.get_stats().
    month : Current month string for the prompt header.

    Returns
    -------
    Plain-text response from the LLM, or an error message string.
    """
    api_key = os.environ.get("GROQ_API_KEY", "").strip()

    if not api_key:
        logger.warning("GROQ_API_KEY is not set; returning placeholder insights.")
        return (
            "⚠️  AI insights unavailable.\n\n"
            "To enable this feature, set the GROQ_API_KEY environment variable with a "
            "free key from https://console.groq.com and restart the server.\n\n"
            "Once configured, the AI will analyse your spending and give personalised "
            "saving tips, overspending alerts, and a month-end prediction."
        )

    try:
        # Import groq only when needed so the app still starts if groq is not
        # installed (the /ai-insights endpoint will just return the error msg).
        from groq import Groq  # type: ignore[import]

        client = Groq(api_key=api_key)
        prompt = _build_prompt(stats, month)

        logger.info("Sending spending summary to Groq (model: llama3-8b-8192).")

        chat_completion = client.chat.completions.create(
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are SmartSpend AI, a helpful personal finance advisor "
                        "for Indian users. You speak clearly and give specific, "
                        "data-backed advice. You never make up numbers."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            model="llama3-8b-8192",
            max_tokens=600,
            temperature=0.55,   # balanced: creative but grounded
        )

        response_text: str = chat_completion.choices[0].message.content.strip()
        logger.info("Groq responded successfully (%d chars).", len(response_text))
        return response_text

    except ImportError:
        logger.error("groq package not installed.")
        return (
            "⚠️  The 'groq' Python package is not installed.\n"
            "Run: pip install groq\n"
            "Then restart the server and try again."
        )
    except Exception as exc:
        logger.exception("Groq API call failed: %s", exc)
        return (
            f"⚠️  AI insights temporarily unavailable.\n\n"
            f"Error: {exc}\n\n"
            "Please check your GROQ_API_KEY and internet connection, then try again."
        )
