"""FastAPI app: upload a statement, get a decision, browse saved applications."""

from contextlib import asynccontextmanager

import pandas as pd
from fastapi import FastAPI, File, Form, HTTPException, UploadFile

from backend import config, db
from backend.pipeline import analyze

MAX_TRANSACTIONS_IN_RESPONSE = 50


@asynccontextmanager
async def lifespan(app):
    """Runs once when the server starts: make sure the database table exists."""
    db.init_db()
    yield


DESCRIPTION = """
Upload a bank statement CSV (`date, description, amount, balance`) and get lending metrics,
an APPROVE / REVIEW / DECLINE decision and a credit memo.

**`annual_rate` is a decimal, not a percent: `0.12` = 12%.** Values above 1 are rejected (422).
"""

app = FastAPI(title="Bank Statement Underwriting Agent", description=DESCRIPTION,
              lifespan=lifespan)


@app.get("/health")
def health():
    """Simple check that the server is running."""
    return {"status": "ok"}


@app.post("/analyze")
def analyze_statement(
    file: UploadFile = File(..., description="Bank statement CSV: date, description, amount, balance"),
    business_name: str = Form(...),
    loan_amount: float = Form(config.DEFAULT_LOAN_AMOUNT, gt=0),
    annual_rate: float = Form(config.DEFAULT_ANNUAL_RATE, ge=0, le=1,
                              description="Annual interest rate as a DECIMAL, not a percent: "
                                          "0.12 = 12%. Must be between 0 and 1."),
    term_months: int = Form(config.DEFAULT_TERM_MONTHS, ge=1, le=360),
):
    """Run the full pipeline on an uploaded CSV, save it, and return the result."""
    # A plain `def` (not async): FastAPI runs it in a thread, so the slow LLM call
    # doesn't block other requests.
    try:
        statement = pd.read_csv(file.file)
        result = analyze(statement, business_name, loan_amount, annual_rate, term_months)
    except ValueError as error:  # bad CSV: missing columns, bad numbers, empty file...
        raise HTTPException(status_code=400, detail=str(error))
    application_id = db.save_application(result)  # the DB keeps every transaction
    return {
        "id": application_id,
        **result,
        "transactions": result["transactions"][:MAX_TRANSACTIONS_IN_RESPONSE],
    }


@app.get("/applications")
def list_applications():
    """All saved applications (id, date, business, loan, decision, DSCR), newest first."""
    return db.list_applications()


@app.get("/applications/{application_id}")
def get_application(application_id: int):
    """The full saved result for one application."""
    application = db.get_application(application_id)
    if application is None:
        raise HTTPException(status_code=404, detail=f"Application {application_id} not found")
    return application
