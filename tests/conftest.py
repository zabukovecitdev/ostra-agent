import os

# The package reads its settings on import, and OLLAMA_BASE_URL has no default.
os.environ.setdefault("OLLAMA_BASE_URL", "http://ollama.test:11434")

import pytest  # noqa: E402
from langchain_core.runnables import RunnableLambda  # noqa: E402

from research_agent import llm  # noqa: E402


class FakeModel:
    """Stands in for the chat model: records the schema and prompt, returns a canned answer."""

    def __init__(self, answer):
        self.answer = answer
        self.schema = None
        self.prompt = None

    def with_structured_output(self, schema):
        self.schema = schema
        return RunnableLambda(self.invoke)

    def invoke(self, prompt):
        self.prompt = prompt
        return self.answer


@pytest.fixture
def fake_model(monkeypatch):
    """Call fake_model(answer) to make every step's model call return `answer`."""

    def install(answer):
        model = FakeModel(answer)
        monkeypatch.setattr(llm, "get_model", lambda: model)
        return model

    return install
