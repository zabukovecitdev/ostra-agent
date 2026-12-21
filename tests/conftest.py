import os

os.environ.setdefault("GATEWAY_BASE_URL", "http://gateway.test/openai/v1")
os.environ.setdefault("GATEWAY_API_KEY", "test-gateway-key")
os.environ.setdefault("LANGFUSE_BASE_URL", "http://langfuse.test")
os.environ.setdefault("LANGFUSE_PUBLIC_KEY", "pk-lf-test")
os.environ.setdefault("LANGFUSE_SECRET_KEY", "sk-lf-test")
os.environ.setdefault("ENVIRONMENT", "local")

import pytest
from langchain_core.runnables import RunnableLambda

from ostra_agent import graph, llm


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


class FakePrompt:
    def __init__(self, name):
        self.name = name

    def compile(self, **variables):
        lines = [f"{key}: {value}" for key, value in variables.items()]
        return [
            {"role": "system", "content": f"system for {self.name}"},
            {"role": "user", "content": "\n".join([self.name, *lines])},
        ]


@pytest.fixture(autouse=True)
def no_langfuse(monkeypatch):
    """Keeps every test away from Langfuse: prompts come from `FakePrompt`, and runs are not traced.

    A fake prompt compiles to a `system` message and a `user` message with the name and
    one `name: value` line per variable.

    Args:
        monkeypatch: The pytest fixture that undoes the change after the test.
    """
    monkeypatch.setattr(llm, "load_prompt", FakePrompt)
    monkeypatch.setattr(graph, "run_config", lambda run_id: {})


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
        monkeypatch.setattr(llm, "get_model", lambda temperature=0.0: model)
        return model

    return install
