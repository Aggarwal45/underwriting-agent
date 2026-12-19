"""Generate 6 months of fake bank statements for 3 small businesses (saved as CSVs)."""

import calendar
import csv
import random
from datetime import date, timedelta
from pathlib import Path

START = date(2026, 6, 1)
END = date(2026, 11, 30)
OUT_DIR = Path(__file__).parent / "samples"


# ---------- small helpers ----------

def all_days():
    """Yield every date from START to END (inclusive)."""
    d = START
    while d <= END:
        yield d
        d += timedelta(days=1)


def month_index(d):
    """Return 0 for June 2026, 1 for July, ... 5 for November."""
    return (d.year - START.year) * 12 + d.month - START.month


def vary(amount, pct):
    """Return amount randomly moved up/down by up to pct (e.g. 0.1 = +/-10%)."""
    return round(amount * random.uniform(1 - pct, 1 + pct), 2)


def add_daily_deposits(rows, description, monthly_totals):
    """One deposit per day; monthly_totals[i] is the target total for month i."""
    for d in all_days():
        days_in_month = calendar.monthrange(d.year, d.month)[1]
        daily_target = monthly_totals[month_index(d)] / days_in_month
        rows.append((d, description, vary(daily_target, 0.25)))


def add_biweekly(rows, description, amount, first_day, pct=0.05):
    """A payment every 14 days starting on first_day (e.g. payroll)."""
    d = first_day
    while d <= END:
        rows.append((d, description, vary(amount, pct)))
        d += timedelta(days=14)


def add_monthly(rows, description, amount, day_of_month, pct=0.0):
    """A payment on the same day every month (e.g. rent, loan payment)."""
    for i in range(6):
        d = date(2026, 6 + i, day_of_month)
        rows.append((d, description, vary(amount, pct)))


def add_twice_weekly(rows, description, monthly_amount, pct=0.15):
    """A purchase every Monday and Thursday, sized to hit monthly_amount."""
    per_purchase = monthly_amount * 12 / 104  # 104 Mon+Thu purchases per year
    for d in all_days():
        if d.weekday() in (0, 3):  # 0 = Monday, 3 = Thursday
            rows.append((d, description, vary(per_purchase, pct)))


def add_on_dates(rows, description, amount, dates):
    """The same fixed amount on a list of 'YYYY-MM-DD' dates (NSF fees, draws...)."""
    for text in dates:
        rows.append((date.fromisoformat(text), description, amount))


# Descriptions no keyword rule understands, so the LLM has to categorize them.
# (description, +1 = money in / -1 = money out)
UNCLEAR = [
    ("POS PURCHASE 4821", -1), ("CHECK #1043", -1), ("ATM WITHDRAWAL", -1),
    ("GOOGLE ADS", -1), ("ACH DEBIT INTUIT QB", -1), ("INSURANCE PREMIUM", -1),
    ("MONTHLY SERVICE FEE", -1), ("ZELLE FROM J SMITH", 1), ("VENMO FROM M LEE", 1),
]


def add_unclear(rows, count=10):
    """Add `count` small transactions with unclear descriptions on random days."""
    days = list(all_days())
    for _ in range(count):
        description, sign = random.choice(UNCLEAR)
        rows.append((random.choice(days), description, sign * round(random.uniform(30, 250), 2)))


def write_statement(filename, rows, start_balance):
    """Sort rows by date, add the running balance, and save as CSV."""
    rows.sort(key=lambda r: r[0])  # stable sort: same-day rows keep their order
    balance = start_balance
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(OUT_DIR / filename, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["date", "description", "amount", "balance"])
        for d, description, amount in rows:
            balance = round(balance + amount, 2)
            writer.writerow([d.isoformat(), description, f"{amount:.2f}", f"{balance:.2f}"])
    print(f"{filename}: {len(rows)} rows, ending balance {balance:,.2f}")


# ---------- the three businesses ----------

def sunrise_bakery():
    """Healthy, stable bakery -> expected APPROVE."""
    rows = []
    add_daily_deposits(rows, "SQUARE INC DEPOSIT", [22_000] * 6)
    add_biweekly(rows, "ADP PAYROLL", -4_000, date(2026, 6, 5))
    add_monthly(rows, "RENT - OAK PROPERTIES", -3_500, 1)
    add_monthly(rows, "CON EDISON UTILITIES", -400, 15, pct=0.10)
    add_monthly(rows, "SBA LOAN PMT", -800, 10)
    add_twice_weekly(rows, "SYSCO FOODS", -3_000)
    add_on_dates(rows, "OWNER DRAW", -2_000, ["2026-07-31", "2026-09-30", "2026-11-27"])
    add_on_dates(rows, "TRANSFER TO SAVINGS", -3_000, ["2026-08-31", "2026-10-30"])
    return rows, 15_000


def metro_repairs():
    """Seasonal repair shop with 2 bounced payments -> expected REVIEW."""
    seasonal = [0.6, 0.8, 1.3, 1.4, 0.9, 0.7]  # June..November multipliers
    rows = []
    add_daily_deposits(rows, "STRIPE TRANSFER", [18_000 * m for m in seasonal])
    add_biweekly(rows, "PAYROLL", -3_500, date(2026, 6, 12))
    add_monthly(rows, "RENT", -2_500, 1)
    add_monthly(rows, "UTILITIES", -400, 15, pct=0.10)
    add_monthly(rows, "BANK LOAN PMT", -600, 10)
    add_twice_weekly(rows, "HOME DEPOT", -2_500)
    add_on_dates(rows, "NSF FEE", -35, ["2026-07-01", "2026-07-10"])
    add_on_dates(rows, "OWNER DRAW", -1_500, ["2026-08-29", "2026-09-30"])
    add_on_dates(rows, "TRANSFER TO SAVINGS", -1_000, ["2026-09-15"])
    return rows, 4_000


def quickship_logistics():
    """Shrinking logistics company, overdrawn often -> expected DECLINE."""
    falling = [20_000, 18_000, 16_000, 14_000, 12_000, 10_000]  # June..November
    rows = []
    add_daily_deposits(rows, "AMAZON MKTPL PAYOUT", falling)
    add_biweekly(rows, "PAYROLL", -4_500, date(2026, 6, 5))
    add_monthly(rows, "RENT", -3_000, 1)
    add_monthly(rows, "UTILITIES", -400, 15, pct=0.10)
    add_monthly(rows, "EQUIPMENT LOAN PMT", -1_500, 10)
    add_twice_weekly(rows, "SHELL FUEL", -2_500)
    add_on_dates(rows, "NSF FEE", -35,
                 ["2026-06-05", "2026-08-17", "2026-09-21", "2026-10-16", "2026-11-13"])
    add_on_dates(rows, "OWNER DRAW", -1_500, ["2026-06-30", "2026-07-31"])
    add_on_dates(rows, "TRANSFER TO SAVINGS", -1_000, ["2026-08-14"])
    return rows, 2_000


if __name__ == "__main__":
    random.seed(42)  # same "random" data every run
    businesses = [
        ("sunrise_bakery.csv", *sunrise_bakery()),
        ("metro_repairs.csv", *metro_repairs()),
        ("quickship_logistics.csv", *quickship_logistics()),
    ]
    # Unclear rows are added after all base data is built, so they don't change it.
    for filename, rows, start_balance in businesses:
        add_unclear(rows)
        write_statement(filename, rows, start_balance)
