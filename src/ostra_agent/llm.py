import threading
import time
from typing import Any, cast

import openai
from langchain_core.exceptions import OutputParserException
from langchain_core.language_models.base import LanguageModelInput
from langchain_core.runnables import Runnable
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, ValidationError

from ostra_agent.config import settings
from ostra_agent.errors import UserFacingError, gateway_failure
from ostra_agent.prompts import load_prompt

LLM_ATTEMPTS = 3
GATEWAY_RETRIES = 1
FAILURES_BEFORE_PAUSE = 3
PAUSE_SECONDS = 30
GATEWAY_ERRORS = (openai.APIConnectionError, openai.InternalServerError, openai.RateLimitError)
BAD_ANSWER_ERRORS = (OutputParserException, ValidationError, ValueError)

failures_in_a_row = 0
paused_until = 0.0
breaker_epoch = 0
breaker_lock = threading.Lock()


def ask[T: BaseModel](schema: type[T], prompt_name: str, temperature: float = 0.0, **variables: object) -> T:
    """Fills a Langfuse chat prompt, sends it to the model through the AI gateway, and parses the answer.

    The prompt goes into the call's metadata, so the trace in Langfuse shows which prompt version
    produced the answer. Output that is cut off or does not match the schema is rare but fatal,
    so the call is tried up to `LLM_ATTEMPTS` times. Gateway trouble is handled by `call_gateway()`.

    Args:
        schema: The pydantic model the answer must match.
        prompt_name: The prompt's name in Langfuse, for example `prompts.PLAN_PROMPT_NAME`.
        temperature: How random the answer is. 0 gives the most repeatable answers.
        **variables: The values for the prompt's variables, for example `topic="rust"`.

    Returns:
        The model's answer as an instance of `schema`.

    Raises:
        OutputParserException: When every attempt returns output that cannot be parsed.
        ValidationError: When every attempt returns output that does not match `schema`.
        UserFacingError: When the prompt cannot be loaded, the gateway is unreachable or rejects the
            call, or calls are paused after repeated gateway failures.
    """
    prompt = load_prompt(prompt_name)
    chain: Runnable[LanguageModelInput, Any] = (
        get_model(temperature)
        .with_structured_output(schema)
        .with_retry(
            retry_if_exception_type=BAD_ANSWER_ERRORS,
            stop_after_attempt=LLM_ATTEMPTS,
            wait_exponential_jitter=False,
        )
        .with_config(metadata={"langfuse_prompt": prompt})
    )
    try:
        # Langfuse returns plain role/content dicts; ChatOpenAI accepts that shape.
        messages = cast(LanguageModelInput, prompt.compile(**variables))
        answer = call_gateway(chain, messages)
    except openai.APIError as error:
        raise gateway_failure(
            error,
            url=str(settings.gateway_base_url).rstrip("/"),
            model=settings.gateway_model,
        ) from error
    # The answer is already a `schema` instance. This only tells the type checker so.
    return schema.model_validate(answer)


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
        default_headers={"langfuse-tags": "ostra-agent"},
    )


def call_gateway[R](chain: Runnable[LanguageModelInput, R], messages: LanguageModelInput) -> R:
    """Runs a model call, with a simple circuit breaker in front of the gateway.

    After `FAILURES_BEFORE_PAUSE` gateway failures in a row, calls stop for `PAUSE_SECONDS`
    and fail at once, so a run does not wait through every timeout. When the pause ends, one
    call goes through to test the gateway while the others keep failing at once. If it fails
    too, the pause starts again.

    Only gateway trouble counts: timeouts, lost connections, 429 and 5xx answers. Any other
    outcome, a good answer or one that cannot be parsed, shows the gateway answered and
    resets the count. The web API runs requests in several threads, so a lock guards the count.

    A call that started before the breaker opened does not change the pause when it finishes.
    A late success, or a late answer that cannot be parsed, would otherwise end the pause
    early. The one test call after a pause is the call that can close it.

    Args:
        chain: The model call to run, as built by `ask()`.
        messages: The compiled chat messages (`system` and `user`) to send to the model.

    Returns:
        What the chain returns.

    Raises:
        UserFacingError: While calls are paused.
    """
    global paused_until
    with breaker_lock:
        now = time.monotonic()
        if now < paused_until:
            raise UserFacingError("AI gateway unavailable, try again in a few seconds", "gateway_paused")
        is_probe = failures_in_a_row >= FAILURES_BEFORE_PAUSE
        if is_probe:
            paused_until = now + PAUSE_SECONDS
        epoch_at_start = breaker_epoch
    try:
        answer = chain.invoke(messages)
    except GATEWAY_ERRORS:
        _count_gateway_failure(is_probe, epoch_at_start)
        raise
    except Exception:
        _count_gateway_answer(is_probe, epoch_at_start)
        raise
    _count_gateway_answer(is_probe, epoch_at_start)
    return answer


def _count_gateway_failure(is_probe: bool, epoch_at_start: int) -> None:
    """Counts one gateway failure, unless this call started before the breaker opened.

    Args:
        is_probe: True when this is the single test call after a pause.
        epoch_at_start: The breaker generation when this call started.
    """
    global failures_in_a_row, paused_until, breaker_epoch
    with breaker_lock:
        if not is_probe and epoch_at_start != breaker_epoch:
            return
        failures_in_a_row += 1
        if failures_in_a_row >= FAILURES_BEFORE_PAUSE:
            paused_until = time.monotonic() + PAUSE_SECONDS
            breaker_epoch += 1


def _count_gateway_answer(is_probe: bool, epoch_at_start: int) -> None:
    """Resets the failure streak after the gateway answers.

    The pause is cleared only by the test call after a pause. A call that was already
    running when the breaker opened leaves the pause alone.

    Args:
        is_probe: True when this is the single test call after a pause.
        epoch_at_start: The breaker generation when this call started.
    """
    global failures_in_a_row, paused_until
    with breaker_lock:
        if not is_probe and epoch_at_start != breaker_epoch:
            return
        failures_in_a_row = 0
        if is_probe:
            paused_until = 0.0
