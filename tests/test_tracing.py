import pytest
from pydantic import SecretStr

from research_agent import tracing
from research_agent.config import settings


@pytest.fixture
def langfuse_settings(monkeypatch):
    """Sets a Langfuse URL and both keys, and replaces the Langfuse client with a fake.

    Args:
        monkeypatch: The pytest fixture that undoes the change after the test.

    Returns:
        The keyword arguments the fake client was created with.
    """
    monkeypatch.setattr(settings, "langfuse_base_url", "https://langfuse.test/")
    monkeypatch.setattr(settings, "langfuse_public_key", "pk-lf-test")
    monkeypatch.setattr(settings, "langfuse_secret_key", SecretStr("sk-lf-test"))
    created = {}
    monkeypatch.setattr(tracing, "Langfuse", lambda **kwargs: created.update(kwargs))
    monkeypatch.setattr(tracing, "CallbackHandler", lambda public_key: f"handler for {public_key}")
    return created


def test_tracing_is_off_without_settings(monkeypatch):
    monkeypatch.setattr(settings, "langfuse_base_url", None)
    monkeypatch.setattr(settings, "langfuse_public_key", None)
    monkeypatch.setattr(settings, "langfuse_secret_key", None)

    assert tracing.tracing_enabled() is False
    assert tracing.run_config("run-1") == {}
    tracing.flush()


def test_tracing_needs_the_url(langfuse_settings, monkeypatch):
    monkeypatch.setattr(settings, "langfuse_base_url", None)

    assert tracing.tracing_enabled() is False


def test_tracing_needs_both_keys(langfuse_settings, monkeypatch):
    monkeypatch.setattr(settings, "langfuse_secret_key", None)

    assert tracing.tracing_enabled() is False


def test_tracing_sends_to_the_configured_langfuse(langfuse_settings):
    run = tracing.run_config("run-1")

    assert langfuse_settings == {
        "public_key": "pk-lf-test",
        "secret_key": "sk-lf-test",
        "base_url": "https://langfuse.test",
    }
    assert run["callbacks"] == ["handler for pk-lf-test"]
    assert run["run_name"] == "research"
    assert run["metadata"]["langfuse_session_id"] == "run-1"
