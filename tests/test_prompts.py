import httpx
import pytest

from research_agent import prompts


class FakeLangfuse:
    def __init__(self, error=None):
        self.error = error
        self.asked = None

    def get_prompt(self, name, label, fetch_timeout_seconds, max_retries):
        self.asked = (name, label, fetch_timeout_seconds, max_retries)
        if self.error:
            raise self.error
        return f"prompt {name}"


def test_load_prompt_fetches_the_production_version(monkeypatch):
    langfuse = FakeLangfuse()
    monkeypatch.setattr(prompts, "start_langfuse", lambda: langfuse)

    assert prompts.load_prompt(prompts.PLAN) == "prompt plan-queries"
    assert langfuse.asked == ("plan-queries", "production", 5, 1)


def test_load_prompt_fails_when_langfuse_is_unavailable(monkeypatch):
    langfuse = FakeLangfuse(error=httpx.ConnectError("connection refused"))
    monkeypatch.setattr(prompts, "start_langfuse", lambda: langfuse)

    with pytest.raises(RuntimeError, match="Langfuse prompt 'rank-results' unavailable: connection refused"):
        prompts.load_prompt(prompts.RANK)
