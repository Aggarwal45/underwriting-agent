"""Write the credit memo: LLM text from the metrics only, or a simple template fallback."""

import json
import re

from backend.llm import ask_llm

SYSTEM_PROMPT = (
    "You are a credit analyst. Write a short credit memo with sections: "
    "Summary, Strengths, Risks, Recommendation. "
    "Use only the numbers provided. Do not invent or change numbers.\n"
    "Rules:\n"
    "- The numbers are already formatted. Copy them exactly as written, INCLUDING the minus "
    "sign: -0.30 stays -0.30 and -$944.16 stays -$944.16. You may also say 'negative', "
    "but never drop the minus sign.\n"
    "- Do not mention ANY number that is not in the data: no comparison amounts, "
    "no thresholds other than those in the reasons, no percentages, no new calculations.\n"
    "- The decision is final and was made by fixed credit rules. Explain it; never change it.\n"
    "- Revenue, expenses, cash flow and debt payments are monthly averages. DSCR and "
    "revenue volatility are ratios. Negative balance days and NSF count are counts.\n"
    "- Use '-' for bullet points, never numbered lists.\n"
    "- Plain text, at most 200 words."
)

MONEY_KEYS = [
    "avg_monthly_revenue", "avg_monthly_operating_expenses", "net_operating_cash_flow",
    "existing_debt_service", "proposed_monthly_payment", "avg_daily_balance",
]
RATIO_KEYS = ["dscr", "revenue_volatility"]

# Readable names sent to the LLM instead of code names like "avg_monthly_revenue".
LABELS = {
    "avg_monthly_revenue": "Average monthly revenue",
    "avg_monthly_operating_expenses": "Average monthly operating expenses",
    "net_operating_cash_flow": "Net operating cash flow (monthly)",
    "existing_debt_service": "Existing monthly debt payments",
    "proposed_monthly_payment": "Proposed monthly loan payment",
    "dscr": "DSCR (debt service coverage ratio)",
    "revenue_volatility": "Revenue volatility",
    "avg_daily_balance": "Average daily balance",
    "negative_balance_days": "Negative balance days",
    "nsf_count": "NSF count",
}

# A number like 7, 0.30, -0.30, $1,660.72 or -$944.16.
# Group 1 = minus sign (hyphen, en dash or unicode minus), only if not glued to a word,
# so the hyphen in "COVID-19" or "1-2" is not read as a minus. Group 2 = the digits.
NUMBER_PATTERN = re.compile(
    r"(?:(?<!\w)([-\u2013\u2212]))?\$?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
)


def format_money(value):
    """Format dollars like $1,660.72 or -$944.16."""
    sign = "-" if value < 0 else ""
    return f"{sign}${abs(value):,.2f}"


def format_metrics(metrics):
    """Turn the metrics into display strings: money '$600.00', ratios '-0.30', counts '7'."""
    formatted = {}
    for key, value in metrics.items():
        if key in MONEY_KEYS:
            formatted[key] = format_money(value)
        elif key in RATIO_KEYS:
            formatted[key] = f"{value:.2f}"
        else:
            formatted[key] = str(value)  # counts
    return formatted


def build_user_prompt(business_name, metrics, decision):
    """The ONLY data the LLM sees: name, formatted metrics, decision and reasons (no transactions)."""
    readable = {LABELS[key]: value for key, value in format_metrics(metrics).items()}
    return json.dumps({
        "business_name": business_name,
        "decision": decision["decision"],
        "reasons": decision["reasons"],
        "metrics": readable,
    }, indent=2, ensure_ascii=False)


def to_number(match):
    """A NUMBER_PATTERN match -> signed float, e.g. '-$1,660.72' -> -1660.72 (rounded to cents)."""
    sign = "-" if match.group(1) else ""
    return round(float(sign + match.group(2).replace(",", "")), 2)


def invented_numbers(memo, source_text):
    """Return every number in the memo that is not in source_text, sign included."""
    allowed = {to_number(m) for m in NUMBER_PATTERN.finditer(source_text)}
    return [m.group(0) for m in NUMBER_PATTERN.finditer(memo) if to_number(m) not in allowed]


def template_memo(business_name, metrics, decision):
    """Fallback memo filled in from the numbers, used when the LLM memo is unavailable or rejected."""
    m = format_metrics(metrics)
    reasons = "\n".join(f"- {reason}" for reason in decision["reasons"])
    return (
        f"Credit Memo: {business_name}\n\n"
        f"Summary\n"
        f"Average monthly revenue is {m['avg_monthly_revenue']} against operating expenses of "
        f"{m['avg_monthly_operating_expenses']}, leaving net operating cash flow of "
        f"{m['net_operating_cash_flow']}. Existing debt service is {m['existing_debt_service']} "
        f"and the proposed payment is {m['proposed_monthly_payment']}, giving a DSCR of "
        f"{m['dscr']}.\n\n"
        f"Key Factors\n{reasons}\n"
        f"- Average daily balance is {m['avg_daily_balance']}.\n\n"
        f"Recommendation\n{decision['decision']}, based on the credit rules above.\n\n"
        f"(Template memo: the AI memo was unavailable or failed the number check.)"
    )


def write_memo(business_name, metrics, decision):
    """Return the LLM memo if every number in it is real; otherwise the template."""
    user_prompt = build_user_prompt(business_name, metrics, decision)
    memo = ask_llm(SYSTEM_PROMPT, user_prompt)
    if not memo or not memo.strip():
        return template_memo(business_name, metrics, decision)
    bad = invented_numbers(memo, user_prompt)  # allowed numbers = what we sent the LLM
    if bad:
        print(f"[memo] LLM memo rejected, number(s) not in the data: {', '.join(bad)}. "
              f"Using template.")
        return template_memo(business_name, metrics, decision)
    return memo.strip()
