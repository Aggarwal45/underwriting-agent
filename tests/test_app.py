"""UI tests for frontend/app.py using Streamlit's AppTest. The LLM is always mocked."""

import os
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from backend import categorize, config, memo

ROOT = Path(__file__).resolve().parent.parent
APP = str(ROOT / "frontend" / "app.py")
SAMPLES_DIR = ROOT / "data" / "samples"


@pytest.fixture(autouse=True)
def no_real_llm_and_temp_db(monkeypatch, tmp_path):
    """No API key, a 'failing' LLM, and a throwaway database for every test."""
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setattr(categorize, "ask_llm", lambda *args, **kwargs: None)
    monkeypatch.setattr(memo, "ask_llm", lambda *args, **kwargs: None)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")


@pytest.fixture
def app():
    """A freshly started app."""
    return AppTest.from_file(APP, default_timeout=60).run()


def decision_badge(at):
    """Text of the big decision badge, e.g. 'APPROVE'."""
    badge = next(m.value for m in at.markdown if "font-size:2.2rem" in m.value)
    return badge.split(">")[1].split("<")[0]


def switch_to_upload(at):
    """Pick 'Upload my own CSV' in the Data source radio."""
    return at.sidebar.radio[0].set_value("Upload my own CSV").run()


def test_sample_mode_shows_only_the_dropdown(app):
    assert app.sidebar.radio[0].value == "Use a sample business"
    assert len(app.sidebar.selectbox) == 1
    assert len(app.sidebar.file_uploader) == 0
    assert len(app.sidebar.download_button) == 0
    assert app.sidebar.text_input[0].value == "Sunrise Bakery"
    assert not app.sidebar.button[0].disabled


@pytest.mark.parametrize("sample, expected", [
    ("Sunrise Bakery", "APPROVE"),
    ("Metro Repairs", "REVIEW"),
    ("Quickship Logistics", "DECLINE"),
])
def test_each_sample_gives_expected_decision(app, sample, expected):
    app.sidebar.selectbox[0].select(sample).run()
    assert app.sidebar.text_input[0].value == sample  # name follows the sample
    app.sidebar.button[0].click().run()
    assert not app.exception
    assert decision_badge(app) == expected
    assert len(app.metric) == 8
    assert len(app.dataframe) == 2  # categorized transactions + past applications


def test_analysis_is_saved_to_past_applications(app):
    assert "No applications saved yet." in [c.value for c in app.caption]
    app.sidebar.selectbox[0].select("Metro Repairs").run()
    app.sidebar.button[0].click().run()
    app.sidebar.selectbox[0].select("Sunrise Bakery").run()
    app.sidebar.button[0].click().run()
    past = app.dataframe[-1].value  # the last table on the page
    assert list(past["Business"]) == ["Sunrise Bakery", "Metro Repairs"]  # newest first
    assert list(past["Decision"]) == ["APPROVE", "REVIEW"]
    assert past["Loan"].iloc[0] == "$50,000.00"


def test_upload_mode_shows_only_uploader_and_disables_analyze(app):
    switch_to_upload(app)
    assert len(app.sidebar.selectbox) == 0
    assert len(app.sidebar.file_uploader) == 1
    assert app.sidebar.download_button[0].label == "Download example CSV"
    assert any("Required columns: date, description, amount, balance" in c.value
               for c in app.sidebar.caption)
    assert app.sidebar.text_input[0].value == ""
    assert app.sidebar.button[0].disabled


def test_upload_and_analyze(app):
    switch_to_upload(app)
    csv_bytes = (SAMPLES_DIR / "metro_repairs.csv").read_bytes()
    app.sidebar.file_uploader[0].set_value(("my_repair_shop.csv", csv_bytes, "text/csv")).run()
    assert app.sidebar.text_input[0].value == "My Repair Shop"  # name from the file name
    assert not app.sidebar.button[0].disabled
    app.sidebar.button[0].click().run()
    assert not app.exception
    assert decision_badge(app) == "REVIEW"


def test_bad_upload_shows_friendly_error(app):
    switch_to_upload(app)
    app.sidebar.file_uploader[0].set_value(("bad.csv", b"date,amount\n2026-06-01,5", "text/csv"))
    app.run()
    app.sidebar.button[0].click().run()
    assert not app.exception
    assert "missing required column" in app.error[0].value


def test_streamlit_secrets_are_used_when_present(monkeypatch):
    monkeypatch.setenv("GROQ_MODEL", "model-from-env")  # monkeypatch restores both after
    at = AppTest.from_file(APP, default_timeout=60)
    at.secrets["GROQ_API_KEY"] = "key-from-secrets"
    at.secrets["GROQ_MODEL"] = "model-from-secrets"
    at.run()
    assert not at.exception
    assert os.environ["GROQ_API_KEY"] == "key-from-secrets"
    assert os.environ["GROQ_MODEL"] == "model-from-secrets"  # secrets win over .env


def test_env_values_kept_when_no_secrets(monkeypatch):
    monkeypatch.setenv("GROQ_MODEL", "model-from-env")
    AppTest.from_file(APP, default_timeout=60).run()  # AppTest starts with empty secrets
    assert os.environ["GROQ_MODEL"] == "model-from-env"
    assert os.environ["GROQ_API_KEY"] == ""  # still the fixture's empty value
