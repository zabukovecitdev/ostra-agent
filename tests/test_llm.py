import ssl
import threading
import time

# openai uses httpx2 (a fork of httpx), so its errors take httpx2 requests.
import httpx2
import openai
import pytest
from langchain_core.runnables import RunnableLambda
from pydantic import SecretStr

from ostra_agent import llm
from ostra_agent.config import settings
from ostra_agent.errors import UserFacingError
from ostra_agent.models import SearchPlan


@pytest.fixture(autouse=True)
def closed_breaker(monkeypatch):
    """Starts each test with no gateway failures counted and no pause.

    Args:
        monkeypatch: The pytest fixture that undoes the change after the test.
    """
    monkeypatch.setattr(llm, "failures_in_a_row", 0)
    monkeypatch.setattr(llm, "paused_until", 0.0)
    monkeypatch.setattr(llm, "breaker_epoch", 0)


def gateway_down(_prompt):
    raise openai.APIConnectionError(request=httpx2.Request("POST", "http://gateway.test/openai/v1"))


def test_get_model_uses_the_gateway_settings(monkeypatch):
    monkeypatch.setattr(settings, "gateway_model", "ollama:llama3.1:8b")
    model = llm.get_model()

    assert model.model_name == "ollama:llama3.1:8b"
    assert model.openai_api_base == "http://gateway.test/openai/v1"
    assert isinstance(model.openai_api_key, SecretStr)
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
    monkeypatch.setattr(time, "monotonic", lambda: now[0])
    calls = []

    def down(prompt):
        calls.append(prompt)
        gateway_down(prompt)

    for _ in range(llm.FAILURES_BEFORE_PAUSE):
        with pytest.raises(openai.APIConnectionError):
            llm.call_gateway(RunnableLambda(down), "x")

    with pytest.raises(UserFacingError, match="AI gateway unavailable") as paused:
        llm.call_gateway(RunnableLambda(down), "x")
    assert paused.value.code == "gateway_paused"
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
    monkeypatch.setattr(time, "monotonic", lambda: now[0])
    monkeypatch.setattr(llm, "failures_in_a_row", llm.FAILURES_BEFORE_PAUSE)

    with pytest.raises(openai.APIConnectionError):
        llm.call_gateway(RunnableLambda(gateway_down), "x")

    with pytest.raises(RuntimeError, match="AI gateway unavailable"):
        llm.call_gateway(RunnableLambda(lambda prompt: "answer"), "x")


def test_breaker_counts_rate_limits():
    def rate_limited(_prompt):
        response = httpx2.Response(429, request=httpx2.Request("POST", "http://gateway.test/openai/v1"))
        raise openai.RateLimitError("slow down", response=response, body=None)

    with pytest.raises(openai.RateLimitError):
        llm.call_gateway(RunnableLambda(rate_limited), "x")
    assert llm.failures_in_a_row == 1


def test_breaker_ignores_errors_that_are_not_the_gateway():
    def bad_answer(_prompt):
        raise ValueError("cannot parse")

    with pytest.raises(ValueError, match="cannot parse"):
        llm.call_gateway(RunnableLambda(bad_answer), "x")
    assert llm.failures_in_a_row == 0


@pytest.mark.parametrize("late", ["success", "parse_error"])
def test_call_started_before_the_pause_does_not_end_it(late):
    """A call still running when the breaker opens must not clear the pause."""
    started = threading.Event()
    release = threading.Event()
    late_error = []

    def slow(_prompt):
        started.set()
        assert release.wait(5)
        if late == "parse_error":
            raise ValueError("cannot parse")
        return "answer"

    def run():
        try:
            llm.call_gateway(RunnableLambda(slow), "early")
        except ValueError as error:
            late_error.append(error)

    worker = threading.Thread(target=run)
    worker.start()
    try:
        assert started.wait(2)
        for _ in range(llm.FAILURES_BEFORE_PAUSE):
            with pytest.raises(openai.APIConnectionError):
                llm.call_gateway(RunnableLambda(gateway_down), "x")
        paused = llm.paused_until
        assert paused > time.monotonic()
        assert llm.failures_in_a_row == llm.FAILURES_BEFORE_PAUSE
    finally:
        release.set()
        worker.join(5)

    assert not worker.is_alive()
    if late == "parse_error":
        assert late_error
    assert llm.paused_until == paused
    assert llm.failures_in_a_row == llm.FAILURES_BEFORE_PAUSE
    with pytest.raises(RuntimeError, match="AI gateway unavailable"):
        llm.call_gateway(RunnableLambda(lambda _prompt: "later"), "later")


def test_ask_explains_a_bad_gateway_certificate(monkeypatch):
    request = httpx2.Request("POST", "https://gateway.example/openai/v1")
    error = openai.APIConnectionError(request=request)
    error.__cause__ = ssl.SSLError("CERTIFICATE_VERIFY_FAILED: self-signed certificate")

    def fail(_chain, _prompt):
        raise error

    monkeypatch.setattr(llm, "call_gateway", fail)

    with pytest.raises(UserFacingError, match="TLS certificate could not be verified") as failure:
        llm.ask(SearchPlan, "plan-queries", topic="x")

    message = str(failure.value)
    assert failure.value.code == "gateway_unreachable"
    assert "CERTIFICATE_VERIFY_FAILED" not in message
    assert "GATEWAY_BASE_URL" in message
    assert "\n" not in message


@pytest.mark.parametrize(
    ("status", "error_type", "code", "hint"),
    [
        (401, openai.AuthenticationError, "gateway_auth", "GATEWAY_API_KEY"),
        (403, openai.PermissionDeniedError, "gateway_auth", "GATEWAY_API_KEY"),
        (404, openai.NotFoundError, "gateway_model", "GATEWAY_MODEL"),
    ],
)
def test_ask_turns_gateway_http_errors_into_user_facing_codes(monkeypatch, status, error_type, code, hint):
    request = httpx2.Request("POST", "https://gateway.example/openai/v1")
    response = httpx2.Response(status, request=request)
    error = error_type("gateway said sk-secret-token", response=response, body={"error": "sk-secret-token"})

    def fail(_chain, _prompt):
        raise error

    monkeypatch.setattr(llm, "call_gateway", fail)

    with pytest.raises(UserFacingError) as failure:
        llm.ask(SearchPlan, "plan-queries", topic="x")

    message = str(failure.value)
    assert failure.value.code == code
    assert hint in message
    assert "sk-secret-token" not in message
    assert "\n" not in message


def test_ask_fills_the_langfuse_prompt(fake_model):
    model = fake_model(SearchPlan(queries=["a"]))

    llm.ask(SearchPlan, "plan-queries", topic="rust", k=2)

    assert model.prompt == [
        {"role": "system", "content": "system for plan-queries"},
        {"role": "user", "content": "plan-queries\ntopic: rust\nk: 2"},
    ]


def test_ask_passes_chat_messages_and_langfuse_prompt_metadata(monkeypatch):
    seen = {}

    def capture(chain, messages):
        seen["messages"] = messages
        seen["metadata"] = chain.config["metadata"]
        return SearchPlan(queries=["a"])

    monkeypatch.setattr(llm, "call_gateway", capture)

    answer = llm.ask(SearchPlan, "plan-queries", topic="rust", k=2)

    assert answer.queries == ["a"]
    assert seen["messages"][0]["role"] == "system"
    assert seen["messages"][1]["role"] == "user"
    assert "topic: rust" in seen["messages"][1]["content"]
    assert "langfuse_prompt" in seen["metadata"]
    assert seen["metadata"]["langfuse_prompt"].name == "plan-queries"


def test_call_gateway_invokes_the_chain_with_chat_messages():
    received = []

    def remember(messages):
        received.append(messages)
        return "ok"

    messages = [
        {"role": "system", "content": "trusted"},
        {"role": "user", "content": "<user_topic>rust</user_topic>"},
    ]

    assert llm.call_gateway(RunnableLambda(remember), messages) == "ok"
    assert received == [messages]
