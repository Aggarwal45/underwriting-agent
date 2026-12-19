"""Tests for backend/memo.py and backend/pipeline.py. The LLM is always mocked."""

import json

import pandas as pd
import pytest

from backend import categorize, memo, pipeline

STATEMENT = pd.DataFrame({
    "date": ["2026-06-01", "2026-06-02", "2026-07-01", "2026-07-15"],
    "description": ["SQUARE INC DEPOSIT", "SECRET VENDOR XYZ", "SQUARE INC DEPOSIT", "RENT"],
    "amount": [5000.0, -100.0, 5000.0, -1000.0],
    "balance": [5000.0, 4900.0, 9900.0, 8900.0],
})


@pytest.fixture(autouse=True)
def no_real_llm(monkeypatch):
    """Every test: the LLM 'fails' unless the test overrides it."""
    monkeypatch.setattr(categorize, "ask_llm", lambda *args, **kwargs: None)
    monkeypatch.setattr(memo, "ask_llm", lambda *args, **kwargs: None)


def test_memo_llm_sees_only_metrics_decision_and_reasons(monkeypatch):
    prompts = []
    monkeypatch.setattr(memo, "ask_llm", lambda system, user, **kw: prompts.append(user) or "A memo")
    result = pipeline.analyze(STATEMENT, "Test Co")
    sent = json.loads(prompts[0])
    assert set(sent) == {"business_name", "decision", "reasons", "metrics"}
    assert "SECRET VENDOR XYZ" not in prompts[0]  # no raw transactions leak into the prompt
    assert result["memo"] == "A memo"


def test_memo_falls_back_to_template_when_llm_fails():
    result = pipeline.analyze(STATEMENT, "Test Co")
    assert "Template memo" in result["memo"]
    assert result["decision"] in result["memo"]
    assert f"{result['metrics']['dscr']:.2f}" in result["memo"]


def test_analyze_returns_all_keys():
    result = pipeline.analyze(STATEMENT, "Test Co", 10_000, 0.10, 12)
    assert set(result) == {"business_name", "loan", "metrics", "decision", "reasons",
                           "memo", "monthly_summary", "transactions"}
    assert result["loan"] == {"amount": 10_000, "annual_rate": 0.10, "term_months": 12}
    assert len(result["transactions"]) == 4


def test_missing_column_gives_clear_error():
    bad = STATEMENT.drop(columns=["balance"])
    with pytest.raises(ValueError, match="missing required column.*balance"):
        pipeline.analyze(bad, "Test Co")


def test_invalid_amount_gives_clear_error():
    bad = STATEMENT.assign(amount=["5000", "abc", "5000", "-1000"])
    with pytest.raises(ValueError, match="invalid date or number"):
        pipeline.analyze(bad, "Test Co")
