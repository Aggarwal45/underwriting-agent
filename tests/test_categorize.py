"""Tests for backend/categorize.py. The LLM is always mocked: no real API calls."""

import json

import pandas as pd
import pytest

from backend import categorize as cat


@pytest.fixture(autouse=True)
def no_real_llm(monkeypatch):
    """Default for every test: the LLM 'fails' (returns None). Tests can override it."""
    monkeypatch.setattr(cat, "ask_llm", lambda *args, **kwargs: None)


def fake_llm(reply_for_batch):
    """Build a fake ask_llm that answers each batch with reply_for_batch(batch) as JSON."""
    calls = []

    def _fake(system_prompt, user_prompt, json_mode=False):
        batch = json.loads(user_prompt)["transactions"]
        calls.append(batch)
        return json.dumps({"results": reply_for_batch(batch)})

    return _fake, calls


@pytest.mark.parametrize("description, amount, expected", [
    ("SQUARE INC DEPOSIT", 750.0, "revenue"),
    ("STRIPE TRANSFER", 500.0, "revenue"),
    ("AMAZON MKTPL PAYOUT", 600.0, "revenue"),
    ("ADP PAYROLL", -4000.0, "payroll"),
    ("RENT - OAK PROPERTIES", -3500.0, "rent"),
    ("CON EDISON UTILITIES", -400.0, "utilities"),
    ("SYSCO FOODS", -300.0, "supplies"),
    ("SHELL FUEL", -250.0, "supplies"),
    ("SBA LOAN PMT", -800.0, "loan_payment"),
    ("TRANSFER TO SAVINGS", -3000.0, "transfer"),
    ("OWNER DRAW", -2000.0, "owner_draw"),
    ("NSF FEE", -35.0, "nsf_fee"),
    ("nsf fee", -35.0, "nsf_fee"),  # case-insensitive
])
def test_rule_matches(description, amount, expected):
    assert cat.rule_category(description, amount) == expected


def test_nsf_is_whole_word_so_transfer_is_not_nsf():
    assert cat.rule_category("STRIPE TRANSFER", 500.0) == "revenue"
    assert cat.rule_category("TRANSFER TO SAVINGS", -100.0) == "transfer"


def test_revenue_keyword_needs_money_in():
    assert cat.rule_category("SECURITY DEPOSIT", -1000.0) is None


def test_no_rule_match_returns_none():
    assert cat.rule_category("POS PURCHASE 4821", -45.0) is None


def test_valid_llm_category_is_used(monkeypatch):
    fake, _ = fake_llm(lambda batch: [{"id": r["id"], "category": "supplies"} for r in batch])
    monkeypatch.setattr(cat, "ask_llm", fake)
    df = pd.DataFrame({"description": ["POS PURCHASE 4821"], "amount": [-45.0]})
    result = cat.categorize(df)
    assert result.loc[0, "category"] == "supplies"
    assert result.loc[0, "source"] == "llm"


def test_invalid_llm_category_becomes_other(monkeypatch):
    fake, _ = fake_llm(lambda batch: [{"id": r["id"], "category": "marketing"} for r in batch])
    monkeypatch.setattr(cat, "ask_llm", fake)
    df = pd.DataFrame({"description": ["GOOGLE ADS"], "amount": [-120.0]})
    result = cat.categorize(df)
    assert result.loc[0, "category"] == "other"
    assert result.loc[0, "source"] == "fallback"


def test_llm_failure_falls_back_to_other():
    # no_real_llm fixture makes ask_llm return None
    df = pd.DataFrame({
        "description": ["SQUARE INC DEPOSIT", "ZELLE FROM J SMITH"],
        "amount": [800.0, 150.0],
    })
    result = cat.categorize(df)
    assert list(result["category"]) == ["revenue", "other"]
    assert list(result["source"]) == ["rule", "fallback"]


def test_llm_not_json_falls_back_to_other(monkeypatch):
    monkeypatch.setattr(cat, "ask_llm", lambda *args, **kwargs: "sorry, I can't help")
    df = pd.DataFrame({"description": ["CHECK #1043"], "amount": [-200.0]})
    assert cat.categorize(df).loc[0, "source"] == "fallback"


def test_only_unmatched_rows_go_to_llm_in_batches_of_50(monkeypatch):
    fake, calls = fake_llm(lambda batch: [{"id": r["id"], "category": "other"} for r in batch])
    monkeypatch.setattr(cat, "ask_llm", fake)
    df = pd.DataFrame({
        "description": ["SQUARE INC DEPOSIT"] * 10 + ["POS PURCHASE"] * 120,
        "amount": [500.0] * 10 + [-20.0] * 120,
    })
    cat.categorize(df)
    assert [len(batch) for batch in calls] == [50, 50, 20]  # 120 unmatched rows, 3 batches
