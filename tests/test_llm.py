"""Tests for backend/llm.py. The Groq client is replaced by a fake: no real API calls."""

from types import SimpleNamespace

import pytest

from backend import config, llm


class FakeGroq:
    """Stands in for groq.Groq and remembers the model it was asked to use."""

    last_model = None

    def __init__(self, api_key, timeout):
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, model, messages, temperature, **extra):
        FakeGroq.last_model = model
        message = SimpleNamespace(content="hello")
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


@pytest.fixture(autouse=True)
def fake_groq(monkeypatch):
    """Every test uses the fake client."""
    FakeGroq.last_model = None
    monkeypatch.setattr(llm, "Groq", FakeGroq)


def test_no_key_returns_none_without_calling_groq(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    assert llm.ask_llm("system", "user") is None
    assert FakeGroq.last_model is None


def test_model_is_read_from_environment_at_call_time(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("GROQ_MODEL", "model-set-later")  # e.g. copied from st.secrets
    assert llm.ask_llm("system", "user") == "hello"
    assert FakeGroq.last_model == "model-set-later"


def test_default_model_when_not_set(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    llm.ask_llm("system", "user")
    assert FakeGroq.last_model == config.DEFAULT_GROQ_MODEL
