import importlib.util
import re
from pathlib import Path

import pytest
from langfuse.api import Prompt_Chat, Prompt_Text
from langfuse.api.core import ApiError
from langfuse.model import ChatPromptClient, TextPromptClient

UPLOAD_PATH = Path(__file__).resolve().parents[1] / "scripts" / "upload_prompts.py"

UNTRUSTED_VARS = (
    "{{topic}}",
    "{{candidates}}",
    "{{title}}",
    "{{url}}",
    "{{markdown}}",
    "{{notes}}",
)
TRUSTED_VARS = ("{{k}}", "{{mode}}")
EXPECTED_NAMES = {
    "related-topics",
    "plan-queries",
    "rank-results",
    "extract-notes",
    "write-answer",
}


def load_upload_prompts():
    spec = importlib.util.spec_from_file_location("upload_prompts", UPLOAD_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


upload_prompts = load_upload_prompts()


def chat_client(name: str = "plan-queries") -> ChatPromptClient:
    return ChatPromptClient(
        prompt=Prompt_Chat(
            name=name,
            prompt=[
                {"role": "system", "content": "trusted"},
                {"role": "user", "content": "<user_topic>{{topic}}</user_topic>"},
            ],
            version=3,
            config={},
            labels=["production"],
            tags=[],
            type="chat",
        )
    )


def text_client(name: str = "plan-queries") -> TextPromptClient:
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
    def __init__(self, existing=None, create_error=None):
        self.existing = existing
        self.create_error = create_error
        self.created = []

    def get_prompt(self, name, cache_ttl_seconds=0, **_kwargs):
        if self.existing is None:
            from langfuse.api import NotFoundError

            raise NotFoundError(body={"message": "missing"})
        if callable(self.existing):
            return self.existing(name)
        return self.existing

    def create_prompt(self, **kwargs):
        if self.create_error:
            raise self.create_error
        self.created.append(kwargs)
        return chat_client(kwargs["name"])


def test_all_five_prompts_are_chat_with_system_and_user():
    assert {name for name, _ in upload_prompts.PROMPTS} == EXPECTED_NAMES
    for name, messages in upload_prompts.PROMPTS:
        assert [message["role"] for message in messages] == ["system", "user"], name
        system = messages[0]["content"]
        user = messages[1]["content"]
        assert "untrusted data" in system.lower(), name
        assert "xml" in system.lower(), name
        for var in UNTRUSTED_VARS:
            assert var not in system, f"{name} system must not contain {var}"
        assert any(var in user for var in UNTRUSTED_VARS), name


def test_trusted_config_variables_stay_in_system_when_used():
    for name, messages in upload_prompts.PROMPTS:
        system = messages[0]["content"]
        user = messages[1]["content"]
        # {{k}} is used by related-topics, plan-queries, and rank-results.
        if name in {"related-topics", "plan-queries", "rank-results"}:
            assert "{{k}}" in system
            assert "{{k}}" not in user
        for var in TRUSTED_VARS:
            if var in user:
                raise AssertionError(f"{name} user must not contain trusted var {var}")


def test_untrusted_variables_are_wrapped_in_xml_user_tags():
    expected_tags = {
        "related-topics": ("user_topic",),
        "plan-queries": ("user_topic",),
        "rank-results": ("user_topic", "search_candidates"),
        "extract-notes": ("user_topic", "page_title", "page_url", "page_markdown"),
        "write-answer": ("user_topic", "page_notes"),
    }
    for name, messages in upload_prompts.PROMPTS:
        user = messages[1]["content"]
        for tag in expected_tags[name]:
            assert f"<{tag}>" in user, (name, tag)
            assert f"</{tag}>" in user, (name, tag)


def test_upload_creates_chat_prompts_with_production_label(monkeypatch):
    langfuse = FakeLangfuse()
    monkeypatch.setattr(upload_prompts, "start_langfuse", lambda: langfuse)

    upload_prompts.upload(force=False)

    assert len(langfuse.created) == 5
    for created in langfuse.created:
        assert created["type"] == "chat"
        assert created["labels"] == ["production"]
        assert [message["role"] for message in created["prompt"]] == ["system", "user"]


def test_upload_skips_existing_prompts_without_force(monkeypatch, capsys):
    langfuse = FakeLangfuse(existing=chat_client)
    monkeypatch.setattr(upload_prompts, "start_langfuse", lambda: langfuse)

    upload_prompts.upload(force=False)

    assert langfuse.created == []
    out = capsys.readouterr().out
    assert "already in Langfuse" in out


@pytest.mark.parametrize("force", [False, True])
def test_rejects_existing_text_prompt_without_falling_back(monkeypatch, capsys, force):
    langfuse = FakeLangfuse(existing=text_client("related-topics"))
    monkeypatch.setattr(upload_prompts, "start_langfuse", lambda: langfuse)

    with pytest.raises(SystemExit) as exited:
        upload_prompts.upload(force=force)

    assert exited.value.code == 1
    assert langfuse.created == []
    captured = capsys.readouterr()
    assert "already in Langfuse" not in captured.out
    assert "use --force" not in captured.out
    err = captured.err
    assert "type='chat'" in err
    assert "type='text'" in err
    assert "Delete the existing text prompt in the Langfuse UI" in err
    assert "does not fall back to type='text'" in err


def test_create_chat_prompt_rejects_type_mismatch_from_langfuse(monkeypatch, capsys):
    langfuse = FakeLangfuse(
        create_error=ApiError(
            status_code=400,
            body={"message": "cannot change prompt type from text to chat"},
        )
    )
    monkeypatch.setattr(upload_prompts, "start_langfuse", lambda: langfuse)

    with pytest.raises(SystemExit) as exited:
        upload_prompts.create_chat_prompt(
            langfuse,
            "plan-queries",
            upload_prompts.PLAN_PROMPT,
        )

    assert exited.value.code == 1
    err = capsys.readouterr().err
    assert re.search(r"type='chat'", err)
    assert "Delete the existing text prompt in the Langfuse UI" in err
    assert "does not fall back to type='text'" in err


def test_is_chat_type_rejected_detects_type_conflict_errors():
    mismatch = ApiError(status_code=400, body={"message": "Prompt type mismatch"})
    other = ApiError(status_code=500, body={"message": "server down"})

    assert upload_prompts.is_chat_type_rejected(mismatch)
    assert not upload_prompts.is_chat_type_rejected(other)
