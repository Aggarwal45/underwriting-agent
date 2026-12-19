"""analyze(): run every step (clean -> categorize -> metrics -> decision -> memo). Used by UI and API."""

from pathlib import Path

import pandas as pd

from backend import config
from backend.categorize import categorize
from backend.decision import make_decision
from backend.memo import write_memo
from backend.metrics import compute_all, monthly_summary

REQUIRED_COLUMNS = ["date", "description", "amount", "balance"]


def clean_statement(df):
    """Check the 4 required columns exist and convert them to the right types."""
    df = df.copy()
    df.columns = [str(col).strip().lower() for col in df.columns]  # " Date" -> "date"
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"CSV is missing required column(s): {', '.join(missing)}. "
                         f"Expected columns: {', '.join(REQUIRED_COLUMNS)}.")
    if df.empty:
        raise ValueError("CSV has no transactions.")
    df = df[REQUIRED_COLUMNS]  # drop any extra columns
    try:
        df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
        df["amount"] = pd.to_numeric(df["amount"])
        df["balance"] = pd.to_numeric(df["balance"])
    except (ValueError, TypeError) as error:
        raise ValueError(f"CSV has an invalid date or number: {error}") from error
    df["description"] = df["description"].fillna("").astype(str)
    return df


def analyze(df, business_name, loan_amount=config.DEFAULT_LOAN_AMOUNT,
            annual_rate=config.DEFAULT_ANNUAL_RATE, term_months=config.DEFAULT_TERM_MONTHS):
    """Run the full underwriting pipeline on a statement and return a JSON-friendly dict."""
    df = categorize(clean_statement(df))                           # rules + LLM
    metrics = compute_all(df, loan_amount, annual_rate, term_months)  # Python math
    decision = make_decision(metrics)                               # fixed rules
    memo = write_memo(business_name, metrics, decision)             # LLM text (metrics only)
    return {
        "business_name": business_name,
        "loan": {"amount": loan_amount, "annual_rate": annual_rate, "term_months": term_months},
        "metrics": metrics,
        "decision": decision["decision"],
        "reasons": decision["reasons"],
        "memo": memo,
        "monthly_summary": monthly_summary(df).to_dict(orient="records"),
        "transactions": df.to_dict(orient="records"),
    }


if __name__ == "__main__":
    # Usage: python -m backend.pipeline   (runs all 3 samples with the default loan)
    samples = Path(__file__).parent.parent / "data" / "samples"
    expected = {"sunrise_bakery": "APPROVE", "metro_repairs": "REVIEW",
                "quickship_logistics": "DECLINE"}
    for stem, want in expected.items():
        name = stem.replace("_", " ").title()  # "sunrise_bakery" -> "Sunrise Bakery"
        result = analyze(pd.read_csv(samples / f"{stem}.csv"), name)
        status = "OK" if result["decision"] == want else f"MISMATCH (expected {want})"
        print(f"\n===== {name}: {result['decision']}  [{status}] =====")
        for reason in result["reasons"]:
            print(f"  - {reason}")
        print(f"\n{result['memo']}")
