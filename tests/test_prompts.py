import ssl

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

    assert prompts.load_prompt(prompts.PLAN_PROMPT_NAME) == "prompt plan-queries"
    assert langfuse.asked == ("plan-queries", "production", 5, 1)


def test_load_prompt_fails_when_langfuse_is_unavailable(monkeypatch):
    langfuse = FakeLangfuse(error=httpx.ConnectError("connection refused"))
    monkeypatch.setattr(prompts, "start_langfuse", lambda: langfuse)

    with pytest.raises(RuntimeError, match="connection refused") as failure:
        prompts.load_prompt(prompts.RANK_PROMPT_NAME)

    message = str(failure.value)
    assert "Could not reach Langfuse at http://langfuse.test" in message
    assert "LANGFUSE_BASE_URL" in message
    assert "\n" not in message


def test_load_prompt_explains_a_bad_certificate(monkeypatch):
    langfuse = FakeLangfuse(error=ssl.SSLError("CERTIFICATE_VERIFY_FAILED: self-signed certificate"))
    monkeypatch.setattr(prompts, "start_langfuse", lambda: langfuse)

    with pytest.raises(RuntimeError, match="TLS certificate could not be verified") as failure:
        prompts.load_prompt(prompts.PLAN_PROMPT_NAME)

    message = str(failure.value)
    assert "CERTIFICATE_VERIFY_FAILED" not in message
    assert "LANGFUSE_BASE_URL" in message
    assert "\n" not in message
