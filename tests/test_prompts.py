import ssl

import httpx
import pytest
from langfuse.api.core import ApiError

from ostra_agent import prompts
from ostra_agent.errors import UserFacingError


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

    with pytest.raises(UserFacingError, match="connection refused") as failure:
        prompts.load_prompt(prompts.RANK_PROMPT_NAME)

    message = str(failure.value)
    assert failure.value.code == "langfuse_unreachable"
    assert "Could not reach Langfuse at http://langfuse.test" in message
    assert "LANGFUSE_BASE_URL" in message
    assert "\n" not in message


def test_load_prompt_explains_a_bad_certificate(monkeypatch):
    langfuse = FakeLangfuse(error=ssl.SSLError("CERTIFICATE_VERIFY_FAILED: self-signed certificate"))
    monkeypatch.setattr(prompts, "start_langfuse", lambda: langfuse)

    with pytest.raises(UserFacingError, match="TLS certificate could not be verified") as failure:
        prompts.load_prompt(prompts.PLAN_PROMPT_NAME)

    message = str(failure.value)
    assert failure.value.code == "langfuse_unreachable"
    assert "CERTIFICATE_VERIFY_FAILED" not in message
    assert "LANGFUSE_BASE_URL" in message
    assert "\n" not in message


@pytest.mark.parametrize(
    ("status", "code", "hint"),
    [
        (401, "langfuse_auth", "LANGFUSE_SECRET_KEY"),
        (403, "langfuse_auth", "LANGFUSE_PUBLIC_KEY"),
        (404, "langfuse_prompt_missing", "upload_prompts.py"),
        (500, "langfuse_error", "HTTP 500"),
    ],
)
def test_load_prompt_names_the_problem_when_langfuse_refuses(monkeypatch, status, code, hint):
    error = ApiError(status_code=status, body={"message": "raw server answer"})
    monkeypatch.setattr(prompts, "start_langfuse", lambda: FakeLangfuse(error=error))

    with pytest.raises(UserFacingError) as failure:
        prompts.load_prompt(prompts.PLAN_PROMPT_NAME)

    assert failure.value.code == code
    assert hint in str(failure.value)
    assert "raw server answer" not in str(failure.value)


def test_langfuse_api_failure_without_a_status_stays_generic():
    error = ApiError(body={"message": "raw server answer"})
    error.status_code = None

    failure = prompts.langfuse_api_failure(error, prompts.PLAN_PROMPT_NAME)

    assert failure.code == "langfuse_error"
    assert "HTTP None" not in str(failure)
    assert "raw server answer" not in str(failure)
    assert "LANGFUSE_BASE_URL" in str(failure)
