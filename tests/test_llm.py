import httpx
import openai
import pytest
from langchain_core.runnables import RunnableLambda

from research_agent import llm
from research_agent.config import settings
from research_agent.models import SearchPlan


@pytest.fixture(autouse=True)
def closed_breaker(monkeypatch):
    """Starts each test with no gateway failures counted and no pause.

    Args:
        monkeypatch: The pytest fixture that undoes the change after the test.
    """
    monkeypatch.setattr(llm, "failures_in_a_row", 0)
    monkeypatch.setattr(llm, "paused_until", 0.0)


def gateway_down(_prompt):
    raise openai.APIConnectionError(request=httpx.Request("POST", "http://gateway.test/openai/v1"))


def test_get_model_uses_the_gateway_settings(monkeypatch):
    monkeypatch.setattr(settings, "gateway_model", "ollama:llama3.1:8b")
    model = llm.get_model()

    assert model.model_name == "ollama:llama3.1:8b"
    assert model.openai_api_base == "http://gateway.test/openai/v1"
    assert model.openai_api_key.get_secret_value() == "test-gateway-key"
    assert model.request_timeout == 120
    assert model.max_retries == 1
    assert model.reasoning_effort == "none"
    assert model.temperature == 0


def test_get_model_can_use_a_higher_temperature():
    assert llm.get_model(0.8).temperature == 0.8


def test_ask_retries_invalid_model_output(fake_model):
    calls = []

    def flaky(_prompt):
        calls.append(1)
        if len(calls) < llm.LLM_ATTEMPTS:
            SearchPlan.model_validate({"queries": "not a list"})
        return SearchPlan(queries=["a"])

    model = fake_model(None)
    model.with_structured_output = lambda schema: RunnableLambda(flaky)

    assert llm.ask(SearchPlan, "plan-queries", topic="x").queries == ["a"]
    assert len(calls) == llm.LLM_ATTEMPTS
    assert llm.failures_in_a_row == 0


def test_breaker_pauses_after_failures_in_a_row(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(llm.time, "monotonic", lambda: now[0])
    calls = []

    def down(prompt):
        calls.append(prompt)
        gateway_down(prompt)

    for _ in range(llm.FAILURES_BEFORE_PAUSE):
        with pytest.raises(openai.APIConnectionError):
            llm.call_gateway(RunnableLambda(down), "x")

    with pytest.raises(RuntimeError, match="AI gateway unavailable"):
        llm.call_gateway(RunnableLambda(down), "x")
    assert len(calls) == llm.FAILURES_BEFORE_PAUSE

    now[0] += llm.PAUSE_SECONDS
    assert llm.call_gateway(RunnableLambda(lambda prompt: "answer"), "x") == "answer"


def test_breaker_resets_after_a_call_that_works():
    with pytest.raises(openai.APIConnectionError):
        llm.call_gateway(RunnableLambda(gateway_down), "x")
    assert llm.failures_in_a_row == 1

    llm.call_gateway(RunnableLambda(lambda prompt: "answer"), "x")
    assert llm.failures_in_a_row == 0


def test_breaker_counts_only_failures_in_a_row():
    def bad_answer(_prompt):
        raise ValueError("cannot parse")

    for call in [gateway_down, gateway_down, bad_answer, gateway_down]:
        with pytest.raises((openai.APIConnectionError, ValueError)):
            llm.call_gateway(RunnableLambda(call), "x")

    assert llm.failures_in_a_row == 1
    assert llm.paused_until == 0.0


def test_breaker_lets_one_test_call_through_after_the_pause(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(llm.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(llm, "failures_in_a_row", llm.FAILURES_BEFORE_PAUSE)

    with pytest.raises(openai.APIConnectionError):
        llm.call_gateway(RunnableLambda(gateway_down), "x")

    with pytest.raises(RuntimeError, match="AI gateway unavailable"):
        llm.call_gateway(RunnableLambda(lambda prompt: "answer"), "x")


def test_breaker_counts_rate_limits():
    def rate_limited(_prompt):
        response = httpx.Response(429, request=httpx.Request("POST", "http://gateway.test/openai/v1"))
        raise openai.RateLimitError("slow down", response=response, body=None)

    with pytest.raises(openai.RateLimitError):
        llm.call_gateway(RunnableLambda(rate_limited), "x")
    assert llm.failures_in_a_row == 1


def test_breaker_ignores_errors_that_are_not_the_gateway():
    def bad_answer(_prompt):
        raise ValueError("cannot parse")

    with pytest.raises(ValueError):
        llm.call_gateway(RunnableLambda(bad_answer), "x")
    assert llm.failures_in_a_row == 0


def test_ask_fills_the_langfuse_prompt(fake_model):
    model = fake_model(SearchPlan(queries=["a"]))

    llm.ask(SearchPlan, "plan-queries", topic="rust", k=2)

    assert model.prompt == "plan-queries\ntopic: rust\nk: 2"
