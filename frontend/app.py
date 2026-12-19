"""Streamlit UI: pick or upload a bank statement, run the pipeline, show decision + memo."""

import os
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # lets "import backend" work with `streamlit run frontend/app.py`

from backend import config, db  # noqa: E402  (must come after the sys.path line)
from backend.memo import format_money  # noqa: E402
from backend.metrics import end_of_day_balances  # noqa: E402
from backend.pipeline import analyze  # noqa: E402

SAMPLES_DIR = ROOT / "data" / "samples"
EXAMPLE_CSV = SAMPLES_DIR / "sunrise_bakery.csv"  # offered as "Download example CSV"
SAMPLES = {
    "Sunrise Bakery": "sunrise_bakery.csv",
    "Metro Repairs": "metro_repairs.csv",
    "Quickship Logistics": "quickship_logistics.csv",
}
# decision -> (background colour, text colour)
BADGE_COLORS = {"APPROVE": ("#1e8e3e", "white"), "REVIEW": ("#f9ab00", "#202124"),
                "DECLINE": ("#d93025", "white")}
SECRET_NAMES = ["GROQ_API_KEY", "GROQ_MODEL"]


def load_secrets():
    """Use GROQ_API_KEY / GROQ_MODEL from st.secrets if present, else keep the .env values."""
    try:
        secrets = dict(st.secrets)
    except FileNotFoundError:  # no secrets.toml (normal when running locally)
        return
    for name in SECRET_NAMES:
        if secrets.get(name):
            os.environ[name] = str(secrets[name])  # backend/llm.py reads these at call time


def sidebar_inputs():
    """Draw the sidebar and return (statement_df, business_name, loan, rate, term, clicked)."""
    st.sidebar.header("Application")
    mode = st.sidebar.radio("Data source", ["Use a sample business", "Upload my own CSV"])

    if mode == "Use a sample business":
        sample = st.sidebar.selectbox("Load sample business", list(SAMPLES))
        source = SAMPLES_DIR / SAMPLES[sample]
        default_name = sample
    else:
        source = st.sidebar.file_uploader("Bank statement CSV", type="csv")  # None until uploaded
        st.sidebar.caption("Required columns: date, description, amount, balance")
        st.sidebar.download_button("Download example CSV", data=EXAMPLE_CSV.read_bytes(),
                                   file_name=EXAMPLE_CSV.name, mime="text/csv",
                                   on_click="ignore")  # downloading doesn't rerun the app
        default_name = Path(source.name).stem.replace("_", " ").title() if source else ""

    # No key, so the box resets to the new default when the sample or file changes.
    business_name = st.sidebar.text_input("Business name", value=default_name)

    loan_amount = st.sidebar.number_input("Loan amount ($)", min_value=1_000,
                                          value=config.DEFAULT_LOAN_AMOUNT, step=5_000)
    rate_pct = st.sidebar.number_input("Annual rate (%)", min_value=0.0, max_value=100.0,
                                       value=config.DEFAULT_ANNUAL_RATE * 100, step=0.5)
    term_months = st.sidebar.number_input("Term (months)", min_value=1, max_value=360,
                                          value=config.DEFAULT_TERM_MONTHS, step=6)
    clicked = st.sidebar.button("Analyze", type="primary", width="stretch",
                                disabled=source is None)  # upload mode, nothing uploaded yet
    return source, business_name, loan_amount, rate_pct / 100, int(term_months), clicked


def show_decision(result):
    """Big coloured decision badge plus the list of reasons."""
    decision = result["decision"]
    background, text = BADGE_COLORS[decision]
    st.markdown(
        f'<div style="background:{background};color:{text};display:inline-block;'
        f'padding:0.4rem 1.4rem;border-radius:0.5rem;font-size:2.2rem;font-weight:700">'
        f"{decision}</div>",
        unsafe_allow_html=True,
    )
    for reason in result["reasons"]:
        st.markdown(f"- {reason}")


def show_metric_cards(m):
    """Two rows of four metric cards."""
    row1 = st.columns(4)
    row1[0].metric("DSCR", f"{m['dscr']:.2f}", border=True)
    row1[1].metric("Avg Monthly Revenue", format_money(m["avg_monthly_revenue"]), border=True)
    row1[2].metric("NSF Count", m["nsf_count"], border=True)
    row1[3].metric("Revenue Volatility", f"{m['revenue_volatility']:.2f}", border=True)
    row2 = st.columns(4)
    row2[0].metric("Avg Daily Balance", format_money(m["avg_daily_balance"]), border=True)
    row2[1].metric("Negative Days", m["negative_balance_days"], border=True)
    row2[2].metric("Proposed Payment", format_money(m["proposed_monthly_payment"]), border=True)
    row2[3].metric("Existing Debt", format_money(m["existing_debt_service"]), border=True)


def show_charts(result):
    """Monthly revenue vs expenses (bars) and daily balance (line with a zero line)."""
    summary = pd.DataFrame(result["monthly_summary"])
    bars = go.Figure([
        go.Bar(name="Revenue", x=summary["month"], y=summary["revenue"], marker_color="#1e8e3e"),
        go.Bar(name="Operating expenses", x=summary["month"], y=summary["expenses"],
               marker_color="#d93025"),
    ])
    bars.update_layout(title="Monthly revenue vs expenses", barmode="group",
                       yaxis_title="$", height=380, margin=dict(t=50, b=20))

    balances = end_of_day_balances(pd.DataFrame(result["transactions"]))
    line = go.Figure(go.Scatter(x=balances.index, y=balances.values, mode="lines",
                                name="Balance", line_color="#1a73e8"))
    line.add_hline(y=0, line_dash="dash", line_color="#d93025")  # below this = overdrawn
    line.update_layout(title="End-of-day balance", yaxis_title="$", height=380,
                       margin=dict(t=50, b=20))

    left, right = st.columns(2)
    left.plotly_chart(bars, width="stretch")
    right.plotly_chart(line, width="stretch")


def show_memo(memo):
    """Credit memo in a bordered box."""
    st.subheader("Credit memo")
    with st.container(border=True):
        # Escape "$" (Streamlit would render "$...$" as maths) and keep line breaks.
        st.markdown(memo.replace("$", "\\$").replace("\n", "  \n"))


def main():
    """Lay out the page and run the analysis when the button is clicked."""
    st.set_page_config(page_title="Underwriting Agent", layout="wide")
    load_secrets()
    st.title("Bank Statement Underwriting Agent")
    st.write("Turns a small business's bank statement into lending metrics, an "
             "APPROVE / REVIEW / DECLINE decision and a credit memo, in seconds instead of hours.")
    st.caption("All numbers computed by Python. The decision is rule-based. "
               "AI only categorizes and writes the memo.")

    db.init_db()  # create the table on first run (does nothing if it exists)
    source, business_name, loan_amount, annual_rate, term_months, clicked = sidebar_inputs()

    if clicked:
        try:
            with st.spinner("Analyzing statement..."):
                statement = pd.read_csv(source)
                result = analyze(statement, business_name, loan_amount, annual_rate, term_months)
            st.session_state["result"] = result
            save_result(result)
        except ValueError as error:  # bad CSV (pandas parse errors are ValueErrors too)
            st.session_state.pop("result", None)
            st.error(f"Could not analyze this file: {error}")

    # Keep the last result on screen while the user opens the expander etc.
    result = st.session_state.get("result")
    if result is None:
        st.info("Choose a sample business or upload a CSV, then click **Analyze**.")
    else:
        show_result(result)
    show_past_applications()


def save_result(result):
    """Save the analysis to SQLite; a failed save shows a warning but keeps the result."""
    try:
        db.save_application(result)
    except sqlite3.Error as error:
        st.warning(f"Analysis finished but could not be saved: {error}")


def show_past_applications():
    """Table of every saved application, newest first."""
    st.subheader("Past applications")
    rows = db.list_applications()
    if not rows:
        st.caption("No applications saved yet.")
        return
    table = pd.DataFrame(rows)
    table["loan_amount"] = table["loan_amount"].map(format_money)
    table = table.rename(columns={"id": "ID", "created_at": "Date", "business_name": "Business",
                                  "loan_amount": "Loan", "decision": "Decision", "dscr": "DSCR"})
    st.dataframe(table, width="stretch", hide_index=True)


def show_result(result):
    """Everything for one analysis: header, decision, cards, charts, memo, transactions."""
    loan = result["loan"]
    st.subheader(f"{result['business_name']}: {format_money(loan['amount'])} at "
                 f"{loan['annual_rate'] * 100:g}% for {loan['term_months']} months")
    show_decision(result)
    show_metric_cards(result["metrics"])
    show_charts(result)
    show_memo(result["memo"])
    with st.expander("Categorized transactions"):
        st.dataframe(pd.DataFrame(result["transactions"]), width="stretch", hide_index=True)


main()
