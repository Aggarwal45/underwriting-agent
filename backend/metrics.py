"""All lending math. Pure Python/pandas: the LLM never computes any of these numbers."""

import pandas as pd

# Outflows in these categories count as operating expenses.
# loan_payment, owner_draw and transfer are deliberately NOT included.
OPERATING_CATEGORIES = ["payroll", "rent", "utilities", "supplies", "nsf_fee", "other"]


def add_month_column(df):
    """Return a copy of df with a 'month' column like '2026-06'."""
    df = df.copy()
    df["month"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m")
    return df


def monthly_totals(df, categories, outflows_only=False):
    """Absolute sum of amounts per month for the given categories (0 for empty months)."""
    df = add_month_column(df)
    all_months = sorted(df["month"].unique())  # every month in the statement counts
    rows = df[df["category"].isin(categories)]
    if outflows_only:
        rows = rows[rows["amount"] < 0]
    totals = rows.groupby("month")["amount"].sum().abs()
    return totals.reindex(all_months, fill_value=0.0)  # months with no rows -> 0


def monthly_payment(principal, annual_rate, term_months):
    """Standard amortized loan payment per month."""
    r = annual_rate / 12  # monthly interest rate
    if r == 0:
        return principal / term_months
    return principal * r / (1 - (1 + r) ** -term_months)


def avg_monthly_revenue(df):
    """Average of total revenue per month."""
    return monthly_totals(df, ["revenue"]).mean()


def avg_monthly_operating_expenses(df):
    """Average per month of operating outflows (excludes loans, owner draws, transfers)."""
    return monthly_totals(df, OPERATING_CATEGORIES, outflows_only=True).mean()


def net_operating_cash_flow(avg_revenue, avg_expenses):
    """Monthly revenue minus monthly operating expenses."""
    return avg_revenue - avg_expenses


def existing_debt_service(df):
    """Average monthly amount already paid on existing loans."""
    return monthly_totals(df, ["loan_payment"]).mean()


def dscr(nocf, existing_debt, proposed_payment):
    """Debt service coverage ratio: cash flow / all monthly debt payments."""
    denominator = existing_debt + proposed_payment
    if denominator == 0:
        return 99.0  # no debt at all -> coverage is effectively unlimited
    return nocf / denominator


def revenue_volatility(df):
    """Coefficient of variation of monthly revenue (population std / mean)."""
    revenue = monthly_totals(df, ["revenue"])
    if revenue.mean() == 0:
        return 0.0  # avoid dividing by zero when there is no revenue
    return revenue.std(ddof=0) / revenue.mean()  # ddof=0 -> population std


def end_of_day_balances(df):
    """Balance after the last transaction of each date."""
    return df.groupby("date", sort=True)["balance"].last()


def avg_daily_balance(df):
    """Mean of the end-of-day balances."""
    return end_of_day_balances(df).mean()


def negative_balance_days(df):
    """Number of dates that ended with a balance below zero."""
    return int((end_of_day_balances(df) < 0).sum())


def nsf_count(df):
    """Number of NSF (bounced payment) fee rows."""
    return int((df["category"] == "nsf_fee").sum())


def monthly_summary(df):
    """Table of month, revenue, expenses (used for charts)."""
    revenue = monthly_totals(df, ["revenue"])
    expenses = monthly_totals(df, OPERATING_CATEGORIES, outflows_only=True)
    return pd.DataFrame({
        "month": revenue.index,
        "revenue": revenue.round(2).values,
        "expenses": expenses.round(2).values,
    })


def compute_all(df, loan_amount, annual_rate, term_months):
    """Compute every metric and return them in one dict, rounded to 2 decimals."""
    revenue = avg_monthly_revenue(df)
    expenses = avg_monthly_operating_expenses(df)
    nocf = net_operating_cash_flow(revenue, expenses)
    existing = existing_debt_service(df)
    payment = monthly_payment(loan_amount, annual_rate, term_months)
    return {
        "avg_monthly_revenue": round(float(revenue), 2),
        "avg_monthly_operating_expenses": round(float(expenses), 2),
        "net_operating_cash_flow": round(float(nocf), 2),
        "existing_debt_service": round(float(existing), 2),
        "proposed_monthly_payment": round(float(payment), 2),
        "dscr": round(float(dscr(nocf, existing, payment)), 2),  # uses unrounded inputs
        "revenue_volatility": round(float(revenue_volatility(df)), 2),
        "avg_daily_balance": round(float(avg_daily_balance(df)), 2),
        "negative_balance_days": negative_balance_days(df),
        "nsf_count": nsf_count(df),
    }
