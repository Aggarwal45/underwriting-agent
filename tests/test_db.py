"""Tests for backend/db.py, using a throwaway database file."""

import pytest

from backend import config, db


@pytest.fixture(autouse=True)
def temp_db(monkeypatch, tmp_path):
    """Point the app at an empty database file for each test."""
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    db.init_db()


def make_result(name, decision, dscr):
    """A minimal pipeline result with the fields the database uses."""
    return {"business_name": name, "loan": {"amount": 50_000}, "decision": decision,
            "metrics": {"dscr": dscr}, "memo": "text", "transactions": [{"amount": 1.5}]}


def test_save_and_get_round_trip():
    new_id = db.save_application(make_result("Sunrise Bakery", "APPROVE", 2.51))
    saved = db.get_application(new_id)
    assert saved["id"] == new_id
    assert saved["business_name"] == "Sunrise Bakery"
    assert saved["transactions"] == [{"amount": 1.5}]  # full result comes back
    assert "created_at" in saved


def test_list_is_newest_first_with_summary_columns():
    db.save_application(make_result("Sunrise Bakery", "APPROVE", 2.51))
    db.save_application(make_result("Quickship Logistics", "DECLINE", -0.3))
    rows = db.list_applications()
    assert [r["business_name"] for r in rows] == ["Quickship Logistics", "Sunrise Bakery"]
    assert set(rows[0]) == {"id", "created_at", "business_name", "loan_amount", "decision", "dscr"}
    assert rows[0]["dscr"] == -0.3


def test_get_missing_application_returns_none():
    assert db.get_application(999) is None


def test_init_db_twice_is_safe():
    db.save_application(make_result("Sunrise Bakery", "APPROVE", 2.51))
    db.init_db()  # must not wipe existing rows
    assert len(db.list_applications()) == 1
