from research_agent import tracing
from research_agent.config import settings


def test_tracing_is_off_without_keys(monkeypatch):
    monkeypatch.setattr(settings, "langfuse_public_key", None)
    monkeypatch.setattr(settings, "langfuse_secret_key", None)

    assert tracing.tracing_enabled() is False
    assert tracing.run_config() == {}
    tracing.flush()  # does nothing, and must not fail


def test_tracing_needs_both_keys(monkeypatch):
    monkeypatch.setattr(settings, "langfuse_public_key", "pk-lf-test")
    monkeypatch.setattr(settings, "langfuse_secret_key", None)

    assert tracing.tracing_enabled() is False


def test_tracing_adds_the_langfuse_handler(monkeypatch):
    monkeypatch.setattr(settings, "langfuse_public_key", "pk-lf-test")
    monkeypatch.setattr(settings, "langfuse_secret_key", "sk-lf-test")
    monkeypatch.setattr(tracing, "CallbackHandler", lambda: "fake handler")

    run = tracing.run_config()
    assert run["callbacks"] == ["fake handler"]
    assert run["run_name"] == "research"
