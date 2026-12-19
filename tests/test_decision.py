"""Tests for backend/decision.py."""

from backend.decision import make_decision


def make_metrics(dscr=2.0, nsf=0, volatility=0.10, negative_days=0):
    """A metrics dict with healthy defaults; override one value per test."""
    return {
        "dscr": dscr,
        "nsf_count": nsf,
        "revenue_volatility": volatility,
        "negative_balance_days": negative_days,
    }


def test_approve_when_all_rules_pass():
    result = make_decision(make_metrics())
    assert result["decision"] == "APPROVE"
    assert len(result["reasons"]) == 4  # one "passed" message per approve rule
    assert "DSCR 2.00 is at or above 1.25" in result["reasons"]


def test_review_when_an_approve_rule_fails():
    result = make_decision(make_metrics(dscr=1.12, nsf=2))
    assert result["decision"] == "REVIEW"
    assert result["reasons"] == ["DSCR 1.12 is below 1.25", "NSF count 2 is above 1"]


def test_decline_when_a_hard_rule_fails():
    result = make_decision(make_metrics(dscr=0.80, nsf=5, negative_days=12))
    assert result["decision"] == "DECLINE"
    assert result["reasons"] == [
        "DSCR 0.80 is below 1.00",
        "NSF count 5 is at or above 4",
        "Negative balance days 12 is above 10",
    ]
