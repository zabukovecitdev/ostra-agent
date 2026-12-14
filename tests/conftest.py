import pytest
from langchain_core.runnables import RunnableLambda

from research_agent import llm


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
