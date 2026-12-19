"""Tests for backend/main.py (FastAPI). LLM mocked, throwaway database."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import categorize, config, memo
from backend.main import app

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "data" / "samples"


@pytest.fixture
def client(monkeypatch, tmp_path):
    """A test client with no real LLM and an empty database."""
    monkeypatch.setattr(categorize, "ask_llm", lambda *args, **kwargs: None)
    monkeypatch.setattr(memo, "ask_llm", lambda *args, **kwargs: None)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    with TestClient(app) as test_client:  # `with` runs the startup step (init_db)
        yield test_client


def upload(client, filename, content, **form):
    """POST a CSV to /analyze with the given form fields."""
    data = {"business_name": "Test Co", **form}
    return client.post("/analyze", files={"file": (filename, content, "text/csv")}, data=data)


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_analyze_sample_returns_decision_and_saves_it(client):
    content = (SAMPLES_DIR / "quickship_logistics.csv").read_bytes()
    response = upload(client, "quickship.csv", content, business_name="Quickship Logistics")
    assert response.status_code == 200
    body = response.json()
    assert body["decision"] == "DECLINE"
    assert body["id"] == 1
    assert len(body["transactions"]) == 50  # response is trimmed to the first 50 rows
    assert body["loan"] == {"amount": 50_000, "annual_rate": 0.12, "term_months": 36}

    listed = client.get("/applications").json()
    assert listed[0]["business_name"] == "Quickship Logistics"
    assert listed[0]["decision"] == "DECLINE"

    full = client.get("/applications/1").json()
    assert len(full["transactions"]) == 285  # the database keeps every row
    assert full["memo"] == body["memo"]


def test_custom_loan_terms_are_used(client):
    content = (SAMPLES_DIR / "sunrise_bakery.csv").read_bytes()
    body = upload(client, "s.csv", content, loan_amount="36000", annual_rate="0",
                  term_months="36").json()
    assert body["metrics"]["proposed_monthly_payment"] == 1000.0  # 36000 / 36 at 0%


def test_bad_csv_returns_400_with_message(client):
    response = upload(client, "bad.csv", b"date,amount\n2026-06-01,5")
    assert response.status_code == 400
    assert "missing required column" in response.json()["detail"]


def test_empty_file_returns_400(client):
    assert upload(client, "empty.csv", b"").status_code == 400


def test_rate_given_as_percent_is_rejected(client):
    content = (SAMPLES_DIR / "sunrise_bakery.csv").read_bytes()
    assert upload(client, "s.csv", content, annual_rate="12").status_code == 422  # must be 0.12


def test_unknown_application_returns_404(client):
    assert client.get("/applications/999").status_code == 404
