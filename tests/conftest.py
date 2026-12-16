import os

os.environ.setdefault("GATEWAY_BASE_URL", "http://gateway.test/openai/v1")
os.environ.setdefault("GATEWAY_API_KEY", "test-gateway-key")

import pytest
from langchain_core.runnables import RunnableLambda

from research_agent import llm


class FakeModel:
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
    """Gives a function that replaces the chat model with a `FakeModel`.

    Args:
        monkeypatch: The pytest fixture that undoes the change after the test.

    Returns:
        A function. `fake_model(answer)` makes every model call return `answer`.
    """

    def install(answer):
        model = FakeModel(answer)
        monkeypatch.setattr(llm, "get_model", lambda: model)
        return model

    return install
