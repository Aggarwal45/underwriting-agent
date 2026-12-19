"""All project settings in one place: LLM model, credit thresholds, default loan."""

from pathlib import Path

from dotenv import load_dotenv

load_dotenv()  # reads GROQ_API_KEY / GROQ_MODEL from a .env file if one exists

# --- LLM ---
# The key and model are read from the environment when the LLM is called
# (filled from .env locally, or from st.secrets on Streamlit Cloud).
# This model is used when GROQ_MODEL isn't set anywhere.
DEFAULT_GROQ_MODEL = "llama-3.3-70b-versatile"

# --- Database (SQLite file in the project root) ---
DB_PATH = Path(__file__).resolve().parent.parent / "underwriting.db"

# --- Default loan request ---
DEFAULT_LOAN_AMOUNT = 50_000
DEFAULT_ANNUAL_RATE = 0.12  # 12% per year
DEFAULT_TERM_MONTHS = 36

# --- Transaction categories (fixed list) ---
CATEGORIES = [
    "revenue", "payroll", "rent", "utilities", "supplies",
    "loan_payment", "transfer", "owner_draw", "nsf_fee", "other",
]

# --- Decision thresholds ---
# DECLINE if any of these is true
DECLINE_DSCR_BELOW = 1.0
DECLINE_NSF_AT_LEAST = 4
DECLINE_NEGATIVE_DAYS_ABOVE = 10

# APPROVE only if all of these are true
APPROVE_DSCR_AT_LEAST = 1.25
APPROVE_NSF_AT_MOST = 1
APPROVE_VOLATILITY_BELOW = 0.30
APPROVE_NEGATIVE_DAYS_AT_MOST = 2
