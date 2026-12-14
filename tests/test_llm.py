from langchain_core.runnables import RunnableLambda

from research_agent import llm
from research_agent.config import settings
from research_agent.models import SearchPlan


def test_get_model_uses_config(monkeypatch):
    monkeypatch.setattr(settings, "ollama_model", "llama3.1:8b")
    assert llm.get_model().model == "llama3.1:8b"


def test_ask_retries_invalid_model_output(fake_model):
    calls = []

    def flaky(_prompt):
        calls.append(1)
        if len(calls) < llm.LLM_ATTEMPTS:
            SearchPlan.model_validate({"queries": "not a list"})
        return SearchPlan(queries=["a"])

    model = fake_model(None)
    model.with_structured_output = lambda schema: RunnableLambda(flaky)

    assert llm.ask(SearchPlan, "x").queries == ["a"]
    assert len(calls) == llm.LLM_ATTEMPTS
