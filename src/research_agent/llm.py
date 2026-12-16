import time

import openai
from langchain_core.exceptions import OutputParserException
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, ValidationError

from research_agent.config import settings

LLM_ATTEMPTS = 3
GATEWAY_RETRIES = 1
FAILURES_BEFORE_PAUSE = 3
PAUSE_SECONDS = 30
GATEWAY_ERRORS = (openai.APIConnectionError, openai.InternalServerError)

failures_in_a_row = 0
paused_until = 0.0


def ask[T: BaseModel](schema: type[T], prompt: str) -> T:
    """Sends a prompt to the model through the AI gateway and parses the answer into a schema.

    Output that is cut off or does not match the schema is rare but fatal, so the call
    is tried up to `LLM_ATTEMPTS` times. Gateway trouble is handled by `call_gateway()`.

    Args:
        schema: The pydantic model the answer must match.
        prompt: The text to send to the model.

    Returns:
        The model's answer as an instance of `schema`.

    Raises:
        OutputParserException: When every attempt returns output that cannot be parsed.
        ValidationError: When every attempt returns output that does not match `schema`.
        RuntimeError: When the gateway keeps failing and calls are paused.
        openai.APIError: When the gateway times out, is unreachable or answers with an error.
    """
    chain = (
        get_model()
        .with_structured_output(schema)
        .with_retry(
            retry_if_exception_type=(OutputParserException, ValidationError, ValueError),
            stop_after_attempt=LLM_ATTEMPTS,
            wait_exponential_jitter=False,
        )
    )
    return call_gateway(chain, prompt)


def get_model() -> ChatOpenAI:
    """Creates the chat model behind the Langfuse AI Gateway.

    The gateway is the only way to reach a model. There is no fallback to another server.

    Returns:
        The chat model, with temperature 0 to make its answers as repeatable as possible.
        A call that times out, loses its connection or gets a 5xx answer is retried once.
    """
    return ChatOpenAI(
        base_url=str(settings.gateway_base_url),
        api_key=settings.gateway_api_key,
        model=settings.gateway_model,
        temperature=0,
        timeout=settings.gateway_timeout,
        max_retries=GATEWAY_RETRIES,
        default_headers={"langfuse-tags": "research-agent"},
    )


def call_gateway(chain, prompt: str):
    """Runs a model call, with a simple circuit breaker in front of the gateway.

    After `FAILURES_BEFORE_PAUSE` gateway failures in a row, calls stop for `PAUSE_SECONDS`
    and fail at once, so a run does not wait through every timeout. Only gateway trouble
    counts: timeouts, lost connections and 5xx answers. A call that works resets the count.

    Args:
        chain: The model call to run, as built by `ask()`.
        prompt: The text to send to the model.

    Returns:
        What the chain returns.

    Raises:
        RuntimeError: While calls are paused.
    """
    global failures_in_a_row, paused_until
    if time.monotonic() < paused_until:
        raise RuntimeError("AI gateway unavailable, try again in a few seconds")
    try:
        answer = chain.invoke(prompt)
    except GATEWAY_ERRORS:
        failures_in_a_row += 1
        if failures_in_a_row >= FAILURES_BEFORE_PAUSE:
            paused_until = time.monotonic() + PAUSE_SECONDS
            failures_in_a_row = 0
        raise
    failures_in_a_row = 0
    return answer
