# Bank Statement Underwriting Agent

Turns a small business's bank statement CSV into lending metrics, an
**APPROVE / REVIEW / DECLINE** decision and a credit memo, in seconds instead of hours.

**Live demo:** _coming soon (Streamlit Cloud link)_

**Screenshot:** _coming soon_
<!-- Save a screenshot as docs/screenshot.png, then replace the line above with:
![Screenshot of the app](docs/screenshot.png) -->

---

## The problem

Small-business lenders decide loans mainly by reading bank statements. Analysts go through
3–6 months of transactions by hand to find revenue, payroll, rent and existing debt, then judge
whether the business can afford a new loan. It takes hours, results vary between analysts, and
mistakes (a missed bounced payment, a wrong cash-flow number) lead to bad loans.

Plain LLMs can't replace this safely: they hallucinate numbers and their decisions aren't auditable.

## The approach

Each job goes to the tool that does it reliably:

| Step | Done by | Why |
|---|---|---|
| Categorize transactions | Keyword rules, LLM only for unclear rows | Rules are exact and free; the LLM handles odd descriptions |
| Compute metrics | Python (pandas) | Math must be exact and testable |
| Decide | Fixed rules with thresholds | Auditable: every reason shows the actual number |
| Write the memo | LLM, from the metrics only | Readable explanation; numbers are checked afterwards |

## Architecture

```mermaid
flowchart LR
    A[CSV] --> B[Clean]
    B --> C["Categorize<br/>(rules + LLM)"]
    C --> D["Metrics<br/>(Python)"]
    D --> E["Decision<br/>(rules)"]
    E --> F["Memo<br/>(LLM)"]
    F --> G["UI / API / SQLite"]
```

```
underwriting-agent/
├── data/
│   ├── generate_statements.py   # makes the 3 fake sample statements (seeded, repeatable)
│   └── samples/                 # sunrise_bakery.csv, metro_repairs.csv, quickship_logistics.csv
├── backend/
│   ├── config.py                # model name, decision thresholds, default loan
│   ├── llm.py                   # one helper to call Groq (returns None on any failure)
│   ├── categorize.py            # keyword rules + LLM fallback
│   ├── metrics.py               # all lending math
│   ├── decision.py              # approve / review / decline rules
│   ├── memo.py                  # LLM memo + number check + template fallback
│   ├── pipeline.py              # analyze(): runs every step (used by UI and API)
│   ├── db.py                    # SQLite save / list / get
│   └── main.py                  # FastAPI app
├── frontend/app.py              # Streamlit UI
└── tests/                       # pytest (the LLM is always mocked)
```

## Input format

A CSV with these columns:

| Column | Meaning |
|---|---|
| `date` | `YYYY-MM-DD` |
| `description` | Bank description, e.g. `SQUARE INC DEPOSIT` |
| `amount` | Positive = money in, negative = money out |
| `balance` | Running balance after the transaction |

## Metric definitions

All metrics are computed in [backend/metrics.py](backend/metrics.py) and rounded to 2 decimals.

| Metric | Definition |
|---|---|
| Proposed monthly payment | Standard amortized payment: `P·r / (1 − (1+r)^−n)`, with `r = annual_rate / 12`; `P / n` when the rate is 0 |
| Avg monthly revenue | Total `revenue` per month, averaged over the months in the statement |
| Avg monthly operating expenses | Outflows in `payroll, rent, utilities, supplies, nsf_fee, other` per month, averaged. Excludes loan payments, owner draws and transfers |
| Net operating cash flow (NOCF) | Avg monthly revenue − avg monthly operating expenses |
| Existing debt service | Average monthly `loan_payment` outflows |
| DSCR | NOCF ÷ (existing debt service + proposed payment). Returns 99 if there are no debt payments at all |
| Revenue volatility | Coefficient of variation of monthly revenue: population std ÷ mean |
| Avg daily balance | Mean of end-of-day balances (balance after each date's last transaction) |
| Negative balance days | Number of dates whose end-of-day balance is below 0 |
| NSF count | Number of `nsf_fee` (bounced payment fee) rows |

## Decision rules

Thresholds live in [backend/config.py](backend/config.py). Rules are checked in this order:

1. **DECLINE** if any of these is true: DSCR < 1.00 · NSF count ≥ 4 · negative balance days > 10
2. **APPROVE** if all of these are true: DSCR ≥ 1.25 · NSF count ≤ 1 · revenue volatility < 0.30 · negative balance days ≤ 2
3. Otherwise **REVIEW**

Every decision comes with reasons that show the actual number, e.g. `DSCR 1.12 is below 1.25`.

## Why the LLM never does math

- **LLMs make up numbers.** In testing, a memo once included a "$10,000" figure that appeared nowhere in the data.
- **A lending decision must be auditable.** "The model thought so" is not a reason a lender can defend; "DSCR 0.85 is below 1.00" is.
- **Python is exact and testable.** Every formula has unit tests on small hand-made tables.

So the LLM has only two jobs:

1. **Categorize** rows that no keyword rule matches (e.g. `ZELLE FROM J SMITH`). Answers outside the fixed category list become `other`.
2. **Write the memo text.** It receives only the computed metrics, the decision and the reasons, never raw transactions. After it replies, code pulls every number out of the memo and checks it against the numbers it was given, sign included. If any number doesn't match, the memo is replaced by a template.

**It works without an API key.** With no key, or if the call fails, categorization uses rules only (unknown → `other`) and the memo uses the template. The metrics and decision don't change.

## Sample data

`python data/generate_statements.py` creates 6 months (2026-06-01 to 2026-11-30) of fake data,
seeded so it's identical on every run. With the default loan of **$50,000 at 12% for 36 months**:

| Business | Story | Decision |
|---|---|---|
| Sunrise Bakery | Steady card sales, no bounced payments | APPROVE |
| Metro Repairs | Seasonal revenue, 2 NSF fees, a few overdrawn days | REVIEW |
| QuickShip Logistics | Falling revenue, 5 NSF fees, often overdrawn | DECLINE |

---

## Run locally

Requires **Python 3.12 or newer** (the pinned pandas/numpy need it; developed on 3.13).

```bash
git clone https://github.com/<your-username>/underwriting-agent.git
cd underwriting-agent
python -m venv .venv
```

Activate the virtual environment:

```bash
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate
```

Install and start the app:

```bash
pip install -r requirements.txt
streamlit run frontend/app.py
```

**Optional: add the AI.** Copy `.env.example` to `.env` and paste your Groq key
(free at [console.groq.com](https://console.groq.com)):

```
GROQ_API_KEY=your-key-here
GROQ_MODEL=openai/gpt-oss-120b
```

Without a key everything still works, using rules-only categorization and the template memo.
The app reads the key from Streamlit secrets (`st.secrets`) if present, otherwise from `.env`.

## Run the tests

```bash
pytest
```

The tests never call the real API: the LLM is mocked and each test uses a throwaway database.

## REST API (FastAPI)

```bash
uvicorn backend.main:app --reload
```

Open <http://127.0.0.1:8000/docs> to try every endpoint in the browser.

| Method | Path | What it does |
|---|---|---|
| GET | `/health` | `{"status": "ok"}` |
| POST | `/analyze` | Multipart form: `file` (CSV), `business_name`, `loan_amount`, `annual_rate`, `term_months`. Runs the pipeline, saves the result, returns JSON (transactions trimmed to the first 50 rows) |
| GET | `/applications` | Saved applications: id, date, business, loan, decision, DSCR (newest first) |
| GET | `/applications/{id}` | The full saved result, with every transaction |

> **`annual_rate` is a decimal, not a percent: `0.12` = 12%.**
> Values above 1 (e.g. `12`) are rejected with a 422 error.
> (The Streamlit sidebar asks for a percent and converts it for you.)

Example:

```bash
curl -X POST http://127.0.0.1:8000/analyze \
  -F "file=@data/samples/metro_repairs.csv" \
  -F "business_name=Metro Repairs" \
  -F "loan_amount=50000" -F "annual_rate=0.12" -F "term_months=36"
```

## Deploy to Streamlit Community Cloud

1. Push this repo to GitHub (sample CSVs included; `.env` is ignored by git).
2. Go to [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub.
3. Click **Create app**, then choose to deploy from a GitHub repository.
4. Set **Repository** to `<your-username>/underwriting-agent`, **Branch** to `main`, and **Main file path** to `frontend/app.py`.
5. Open **Advanced settings**:
   - **Python version:** 3.12 or 3.13.
   - **Secrets:** paste:
     ```toml
     GROQ_API_KEY = "your-key-here"
     GROQ_MODEL = "openai/gpt-oss-120b"
     ```
6. Click **Deploy**. The first build installs `requirements.txt` and takes a few minutes.

> **SQLite storage is for demo only.** On Streamlit Cloud, "Past applications" are saved to a
> SQLite file on the app's temporary disk. They are **lost whenever the app restarts,
> redeploys or goes to sleep**, and all visitors share the same list. A real deployment would
> use a hosted database (e.g. Postgres).

## Tech stack

| Part | Tool |
|---|---|
| Language | Python 3.12+ |
| Data | pandas |
| LLM | Groq API (`groq`) |
| Backend API | FastAPI + uvicorn |
| Database | SQLite (built-in `sqlite3`) |
| Frontend | Streamlit + Plotly |
| Tests | pytest |
| Config | python-dotenv (`.env`) / Streamlit secrets |
