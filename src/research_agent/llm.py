import threading
import time

import openai
from langchain_core.exceptions import OutputParserException
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, ValidationError

from research_agent.config import settings
from research_agent.prompts import load_prompt

LLM_ATTEMPTS = 3
GATEWAY_RETRIES = 1
FAILURES_BEFORE_PAUSE = 3
PAUSE_SECONDS = 30
GATEWAY_ERRORS = (openai.APIConnectionError, openai.InternalServerError, openai.RateLimitError)
BAD_ANSWER_ERRORS = (OutputParserException, ValidationError, ValueError)

failures_in_a_row = 0
paused_until = 0.0
breaker_lock = threading.Lock()


def ask[T: BaseModel](schema: type[T], prompt_name: str, temperature: float = 0.0, **variables: object) -> T:
    """Fills a Langfuse prompt, sends it to the model through the AI gateway, and parses the answer.

    The prompt goes into the call's metadata, so the trace in Langfuse shows which prompt version
    produced the answer. Output that is cut off or does not match the schema is rare but fatal,
    so the call is tried up to `LLM_ATTEMPTS` times. Gateway trouble is handled by `call_gateway()`.

    Args:
        schema: The pydantic model the answer must match.
        prompt_name: The prompt's name in Langfuse, for example `prompts.PLAN`.
        temperature: How random the answer is. 0 gives the most repeatable answers.
        **variables: The values for the prompt's variables, for example `topic="rust"`.

    Returns:
        The model's answer as an instance of `schema`.

    Raises:
        OutputParserException: When every attempt returns output that cannot be parsed.
        ValidationError: When every attempt returns output that does not match `schema`.
        RuntimeError: When the prompt cannot be loaded, or the gateway keeps failing and calls are paused.
        openai.APIError: When the gateway times out, is unreachable or answers with an error.
    """
    prompt = load_prompt(prompt_name)
    chain = (
        get_model(temperature)
        .with_structured_output(schema)
        .with_retry(
            retry_if_exception_type=BAD_ANSWER_ERRORS,
            stop_after_attempt=LLM_ATTEMPTS,
            wait_exponential_jitter=False,
        )
        .with_config(metadata={"langfuse_prompt": prompt})
    )
    return call_gateway(chain, prompt.compile(**variables))


def get_model(temperature: float = 0.0) -> ChatOpenAI:
    """Creates the chat model behind the Langfuse AI Gateway.

    The gateway is the only way to reach a model. There is no fallback to another server.

    Args:
        temperature: How random the answers are. The default 0 makes them as repeatable as possible.

    Returns:
        The chat model.
        A call that times out, loses its connection or gets a 5xx answer is retried once.
        Thinking is turned off (`reasoning_effort="none"`): the agent only needs the JSON
        answer, and thinking makes every call much slower.
    """
    return ChatOpenAI(
        base_url=str(settings.gateway_base_url),
        api_key=settings.gateway_api_key,
        model=settings.gateway_model,
        temperature=temperature,
        reasoning_effort="none",
        timeout=settings.gateway_timeout,
        max_retries=GATEWAY_RETRIES,
        default_headers={"langfuse-tags": "research-agent"},
    )


def call_gateway(chain, prompt: str):
    """Runs a model call, with a simple circuit breaker in front of the gateway.

    After `FAILURES_BEFORE_PAUSE` gateway failures in a row, calls stop for `PAUSE_SECONDS`
    and fail at once, so a run does not wait through every timeout. When the pause ends, one
    call goes through to test the gateway while the others keep failing at once. If it fails
    too, the pause starts again.

    Only gateway trouble counts: timeouts, lost connections, 429 and 5xx answers. Any other
    outcome, a good answer or one that cannot be parsed, shows the gateway answered and
    resets the count. The web API runs requests in several threads, so a lock guards the count.

    Args:
        chain: The model call to run, as built by `ask()`.
        prompt: The text to send to the model.

    Returns:
        What the chain returns.

    Raises:
        RuntimeError: While calls are paused.
    """
    global failures_in_a_row, paused_until
    with breaker_lock:
        now = time.monotonic()
        if now < paused_until:
            raise RuntimeError("AI gateway unavailable, try again in a few seconds")
        if failures_in_a_row >= FAILURES_BEFORE_PAUSE:
            paused_until = now + PAUSE_SECONDS
    try:
        answer = chain.invoke(prompt)
    except GATEWAY_ERRORS:
        with breaker_lock:
            failures_in_a_row += 1
            if failures_in_a_row >= FAILURES_BEFORE_PAUSE:
                paused_until = time.monotonic() + PAUSE_SECONDS
        raise
    except Exception:
        with breaker_lock:
            failures_in_a_row = 0
            paused_until = 0.0
        raise
    with breaker_lock:
        failures_in_a_row = 0
        paused_until = 0.0
    return answer
