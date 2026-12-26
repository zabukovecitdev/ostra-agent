import ssl

import httpx
import pytest
from langfuse.api import Prompt_Chat, Prompt_Text
from langfuse.api.core import ApiError
from langfuse.model import ChatPromptClient, TextPromptClient

from ostra_agent import prompts
from ostra_agent.errors import UserFacingError


def chat_prompt(name: str = "plan-queries") -> ChatPromptClient:
    return ChatPromptClient(
        prompt=Prompt_Chat(
            name=name,
            prompt=[
                {"role": "system", "content": "trusted"},
                {"role": "user", "content": "<user_topic>{{topic}}</user_topic>"},
            ],
            version=1,
            config={},
            labels=["production"],
            tags=[],
            type="chat",
        )
    )


def text_prompt(name: str = "plan-queries") -> TextPromptClient:
    return TextPromptClient(
        prompt=Prompt_Text(
            name=name,
            prompt="Topic: {{topic}}",
            version=1,
            config={},
            labels=["production"],
            tags=[],
            type="text",
        )
    )


class FakeLangfuse:
    def __init__(self, result=None, error=None):
        self.result = result if result is not None else chat_prompt()
        self.error = error
        self.asked = None

    def get_prompt(self, name, label, type="text", fetch_timeout_seconds=None, max_retries=None):  # noqa: A002
        self.asked = {
            "name": name,
            "label": label,
            "type": type,
            "fetch_timeout_seconds": fetch_timeout_seconds,
            "max_retries": max_retries,
        }
        if self.error:
            raise self.error
        return self.result


def test_load_prompt_fetches_the_production_chat_version(monkeypatch):
    langfuse = FakeLangfuse(result=chat_prompt("plan-queries"))
    monkeypatch.setattr(prompts, "start_langfuse", lambda: langfuse)

    prompt = prompts.load_prompt(prompts.PLAN_PROMPT_NAME)

    assert isinstance(prompt, ChatPromptClient)
    assert langfuse.asked == {
        "name": "plan-queries",
        "label": "production",
        "type": "chat",
        "fetch_timeout_seconds": 5,
        "max_retries": 1,
    }


def test_load_prompt_rejects_a_text_prompt(monkeypatch):
    langfuse = FakeLangfuse(result=text_prompt())
    monkeypatch.setattr(prompts, "start_langfuse", lambda: langfuse)

    with pytest.raises(UserFacingError, match="not type='chat'") as failure:
        prompts.load_prompt(prompts.PLAN_PROMPT_NAME)

    assert failure.value.code == "langfuse_prompt_type"
    assert "upload_prompts.py" in str(failure.value)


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
