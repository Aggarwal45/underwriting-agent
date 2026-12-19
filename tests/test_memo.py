"""Tests for backend/memo.py: number formatting and the invented-number check. LLM mocked."""

import pytest

from backend import memo

METRICS = {
    "avg_monthly_revenue": 15051.91,
    "avg_monthly_operating_expenses": 15996.07,
    "net_operating_cash_flow": -944.16,
    "existing_debt_service": 1500.0,
    "proposed_monthly_payment": 1660.72,
    "dscr": -0.3,
    "revenue_volatility": 0.24,
    "avg_daily_balance": -4867.83,
    "negative_balance_days": 132,
    "nsf_count": 5,
}
DECISION = {"decision": "DECLINE", "reasons": [
    "DSCR -0.30 is below 1.00",
    "NSF count 5 is at or above 4",
    "Negative balance days 132 is above 10",
]}

CLEAN_MEMO = (
    "Summary\nQuickship Logistics has revenue of $15,051.91 and expenses of $15,996.07, "
    "so cash flow is -$944.16. DSCR is -0.30.\n"
    "Risks\n- DSCR -0.30 is below 1.00\n- 5 NSF fees and 132 negative days (limit 10).\n"
    "Recommendation\nDECLINE."
)


@pytest.fixture(autouse=True)
def no_real_llm(monkeypatch):
    """Every test: the LLM 'fails' unless the test overrides it."""
    monkeypatch.setattr(memo, "ask_llm", lambda *args, **kwargs: None)


def test_format_metrics_gives_clean_strings():
    formatted = memo.format_metrics(METRICS)
    assert formatted["existing_debt_service"] == "$1,500.00"
    assert formatted["net_operating_cash_flow"] == "-$944.16"
    assert formatted["dscr"] == "-0.30"
    assert formatted["revenue_volatility"] == "0.24"
    assert formatted["nsf_count"] == "5"


def test_invented_numbers_reads_dollars_commas_and_decimals():
    assert memo.invented_numbers("Revenue $1,660.72, DSCR 0.3", "1660.72 and 0.30") == []
    assert memo.invented_numbers("Revenue above $10,000", "1660.72") == ["$10,000"]


def test_number_check_is_sign_strict():
    source = "DSCR -0.30, cash flow -$944.16, revenue $15,051.91"
    assert memo.invented_numbers("DSCR -0.30 and cash flow -$944.16", source) == []
    assert memo.invented_numbers("DSCR \u20130.30 (en dash)", source) == []  # LLMs often use –
    assert memo.invented_numbers("DSCR 0.30", source) == ["0.30"]             # minus dropped
    assert memo.invented_numbers("cash flow $944.16", source) == ["$944.16"]
    assert memo.invented_numbers("revenue -$15,051.91", source) == ["-$15,051.91"]  # minus added


def test_hyphen_inside_a_word_is_not_a_minus_sign():
    assert memo.invented_numbers("a 12-month view", "12 and month") == []


def test_clean_memo_passes_the_number_check(monkeypatch):
    monkeypatch.setattr(memo, "ask_llm", lambda *args, **kwargs: CLEAN_MEMO)
    assert memo.write_memo("Quickship Logistics", METRICS, DECISION) == CLEAN_MEMO


def test_memo_with_invented_number_falls_back_to_template(monkeypatch, capsys):
    bad_memo = CLEAN_MEMO + "\nStrengths\n- Avg monthly revenue exceeds $10,000."
    monkeypatch.setattr(memo, "ask_llm", lambda *args, **kwargs: bad_memo)
    result = memo.write_memo("Quickship Logistics", METRICS, DECISION)
    assert "Template memo" in result
    assert "10,000" in capsys.readouterr().out  # the failing number is logged


def test_negative_dscr_written_as_positive_falls_back_to_template(monkeypatch, capsys):
    flipped = CLEAN_MEMO.replace("DSCR is -0.30", "DSCR is 0.30")
    monkeypatch.setattr(memo, "ask_llm", lambda *args, **kwargs: flipped)
    result = memo.write_memo("Quickship Logistics", METRICS, DECISION)
    assert "Template memo" in result
    assert "0.30" in capsys.readouterr().out


def test_prompt_uses_readable_labels_not_code_names():
    prompt = memo.build_user_prompt("Quickship Logistics", METRICS, DECISION)
    assert "Average monthly revenue" in prompt
    assert "avg_monthly_revenue" not in prompt
    assert "-$944.16" in prompt and "-0.30" in prompt


def test_percentage_counts_as_invented(monkeypatch):
    # 0.24 volatility rewritten as "24%" is a changed number -> rejected
    monkeypatch.setattr(memo, "ask_llm", lambda *args, **kwargs: "Volatility is 24%.")
    assert "Template memo" in memo.write_memo("Quickship Logistics", METRICS, DECISION)


def test_template_uses_clean_formatting():
    text = memo.template_memo("Quickship Logistics", METRICS, DECISION)
    assert "-$944.16" in text
    assert "DSCR of -0.30" in text
