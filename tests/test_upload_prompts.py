import importlib.util
import re
from pathlib import Path

import pytest
from langfuse.api import NotFoundError, Prompt_Chat, Prompt_Text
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
TRUSTED_VARS = ("{{k}}",)
EXPECTED_NAMES = {
    "related-topics",
    "plan-queries",
    "rank-results",
    "extract-notes",
    "write-answer",
}
TRICKY_VALUE = "a {brace} and {{mustache}}\nsecond line"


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
        self.asked = []

    def get_prompt(self, name, label=None, cache_ttl_seconds=0, **_kwargs):
        self.asked.append({"name": name, "label": label, "cache_ttl_seconds": cache_ttl_seconds})
        if self.existing is None:
            raise NotFoundError(body={"message": "missing"})
        if isinstance(self.existing, dict):
            if name not in self.existing:
                raise NotFoundError(body={"message": "missing"})
            return self.existing[name]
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


def test_write_answer_system_refers_to_page_notes_tag():
    system = upload_prompts.WRITE_ANSWER_SYSTEM
    assert "from the notes above" not in system
    assert "<page_notes>" in system


def test_upload_creates_chat_prompts_with_production_label(monkeypatch):
    langfuse = FakeLangfuse()
    monkeypatch.setattr(upload_prompts, "start_langfuse", lambda: langfuse)

    upload_prompts.upload(force=False)

    assert len(langfuse.created) == 5
    assert {asked["name"] for asked in langfuse.asked} == EXPECTED_NAMES
    assert all(asked["label"] == upload_prompts.PROMPT_LABEL for asked in langfuse.asked)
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


def test_upload_prechecks_all_prompts_before_any_create(monkeypatch, capsys):
    """A later text prompt must fail before any earlier prompt is uploaded."""
    # Only write-answer exists as text; earlier names are missing so they would upload first
    # without a pre-check.
    langfuse = FakeLangfuse(existing={"write-answer": text_client("write-answer")})
    monkeypatch.setattr(upload_prompts, "start_langfuse", lambda: langfuse)

    with pytest.raises(SystemExit) as exited:
        upload_prompts.upload(force=False)

    assert exited.value.code == 1
    assert langfuse.created == []
    assert {asked["name"] for asked in langfuse.asked} == EXPECTED_NAMES
    assert all(asked["label"] == upload_prompts.PROMPT_LABEL for asked in langfuse.asked)
    err = capsys.readouterr().err
    assert "write-answer" in err
    assert "Delete the existing text prompt in the Langfuse UI" in err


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
    mismatch_400 = ApiError(status_code=400, body={"message": "Prompt type mismatch"})
    mismatch_409 = ApiError(status_code=409, body={"message": "cannot change type from text to chat"})
    mismatch_500 = ApiError(status_code=500, body={"message": "Prompt type mismatch"})
    other_500 = ApiError(status_code=500, body={"message": "server down"})

    assert upload_prompts.is_chat_type_rejected(mismatch_400)
    assert upload_prompts.is_chat_type_rejected(mismatch_409)
    assert not upload_prompts.is_chat_type_rejected(mismatch_500)
    assert not upload_prompts.is_chat_type_rejected(other_500)


def test_prompt_templates_compile_with_tricky_user_values():
    for name, messages in upload_prompts.PROMPTS:
        client = ChatPromptClient(
            prompt=Prompt_Chat(
                name=name,
                prompt=list(messages),
                version=1,
                config={},
                labels=["production"],
                tags=[],
                type="chat",
            )
        )
        variables: dict[str, object] = {"topic": TRICKY_VALUE}
        if "{{k}}" in messages[0]["content"]:
            variables["k"] = 3
        if "{{candidates}}" in messages[1]["content"]:
            variables["candidates"] = TRICKY_VALUE
        if "{{title}}" in messages[1]["content"]:
            variables["title"] = TRICKY_VALUE
        if "{{url}}" in messages[1]["content"]:
            variables["url"] = TRICKY_VALUE
        if "{{markdown}}" in messages[1]["content"]:
            variables["markdown"] = TRICKY_VALUE
        if "{{notes}}" in messages[1]["content"]:
            variables["notes"] = TRICKY_VALUE

        compiled = client.compile(**variables)

        assert [message["role"] for message in compiled] == ["system", "user"], name
        user = compiled[1]["content"]
        assert TRICKY_VALUE in user, name
        assert "{{topic}}" not in user, name
