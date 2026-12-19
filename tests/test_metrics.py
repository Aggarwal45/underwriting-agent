"""Tests for backend/metrics.py using tiny hand-made statements."""

import pandas as pd
import pytest

from backend import metrics


def make_df(rows):
    """Build a statement DataFrame from (date, amount, balance, category) tuples."""
    return pd.DataFrame(rows, columns=["date", "amount", "balance", "category"])


# Two months. Revenue: June 1000, July 3000. Operating expenses: June 300, July 500.
SAMPLE = make_df([
    ("2026-06-01", 1000, 1000, "revenue"),
    ("2026-06-05", -200, 800, "payroll"),
    ("2026-06-10", -100, 700, "rent"),
    ("2026-06-15", -400, 300, "loan_payment"),  # debt, not an operating expense
    ("2026-06-20", -250, 50, "owner_draw"),     # not an operating expense
    ("2026-07-01", 3000, 3050, "revenue"),
    ("2026-07-02", -500, 2550, "supplies"),
    ("2026-07-03", -600, 1950, "loan_payment"),
    ("2026-07-04", -1000, 950, "transfer"),     # not an operating expense
])


def test_monthly_payment_standard_loan():
    assert metrics.monthly_payment(50_000, 0.12, 36) == pytest.approx(1660.72, abs=0.01)


def test_monthly_payment_zero_rate():
    assert metrics.monthly_payment(36_000, 0.0, 36) == 1000


def test_avg_monthly_revenue():
    assert metrics.avg_monthly_revenue(SAMPLE) == 2000  # (1000 + 3000) / 2


def test_operating_expenses_exclude_loans_draws_transfers():
    assert metrics.avg_monthly_operating_expenses(SAMPLE) == 400  # (300 + 500) / 2


def test_existing_debt_service():
    assert metrics.existing_debt_service(SAMPLE) == 500  # (400 + 600) / 2


def test_net_operating_cash_flow():
    assert metrics.net_operating_cash_flow(2000, 400) == 1600


def test_dscr_math():
    assert metrics.dscr(nocf=3000, existing_debt=500, proposed_payment=1000) == 2.0


def test_dscr_zero_denominator_returns_large_number():
    assert metrics.dscr(nocf=3000, existing_debt=0, proposed_payment=0) == 99.0


def test_revenue_volatility():
    # monthly revenue 1000 and 3000: mean 2000, population std 1000 -> 0.5
    assert metrics.revenue_volatility(SAMPLE) == pytest.approx(0.5)


def test_month_without_revenue_counts_as_zero():
    df = make_df([
        ("2026-06-01", 1000, 1000, "revenue"),
        ("2026-07-01", -100, 900, "rent"),  # July has no revenue at all
    ])
    assert metrics.avg_monthly_revenue(df) == 500  # (1000 + 0) / 2


def test_nsf_count():
    df = make_df([
        ("2026-06-01", -35, -35, "nsf_fee"),
        ("2026-06-02", 100, 65, "revenue"),
        ("2026-06-03", -35, 30, "nsf_fee"),
    ])
    assert metrics.nsf_count(df) == 2


def test_negative_balance_days_uses_end_of_day_balance():
    df = make_df([
        ("2026-06-01", -500, -100, "rent"),    # dips negative...
        ("2026-06-01", 300, 200, "revenue"),   # ...but ends the day positive -> not counted
        ("2026-06-02", -300, -100, "payroll"),
        ("2026-06-02", -50, -150, "other"),    # same day, counted once
        ("2026-06-03", -10, -160, "other"),
    ])
    assert metrics.negative_balance_days(df) == 2  # June 2 and June 3


def test_avg_daily_balance():
    df = make_df([
        ("2026-06-01", 100, 100, "revenue"),
        ("2026-06-01", 100, 200, "revenue"),  # end of day = 200
        ("2026-06-02", -200, 0, "rent"),      # end of day = 0
    ])
    assert metrics.avg_daily_balance(df) == 100


def test_monthly_summary():
    summary = metrics.monthly_summary(SAMPLE)
    assert list(summary["month"]) == ["2026-06", "2026-07"]
    assert list(summary["revenue"]) == [1000, 3000]
    assert list(summary["expenses"]) == [300, 500]


def test_compute_all_returns_rounded_metrics():
    result = metrics.compute_all(SAMPLE, loan_amount=50_000, annual_rate=0.12, term_months=36)
    assert result["proposed_monthly_payment"] == 1660.72
    # NOCF 1600 / (500 existing + 1660.72 proposed) = 0.7405...
    assert result["dscr"] == 0.74
    assert result["nsf_count"] == 0
