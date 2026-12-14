from langchain_core.exceptions import OutputParserException
from langchain_ollama import ChatOllama
from pydantic import BaseModel, ValidationError

from research_agent.config import settings

LLM_ATTEMPTS = 3


def ask[T: BaseModel](schema: type[T], prompt: str) -> T:
    """Sends a prompt to the model and parses the answer into a schema.

    Output that is cut off or does not match the schema is rare but fatal, so the call
    is tried up to `LLM_ATTEMPTS` times.

    Args:
        schema: The pydantic model the answer must match.
        prompt: The text to send to the model.

    Returns:
        The model's answer as an instance of `schema`.

    Raises:
        OutputParserException: When every attempt returns output that cannot be parsed.
        ValidationError: When every attempt returns output that does not match `schema`.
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
    return chain.invoke(prompt)


def get_model() -> ChatOllama:
    """Creates the chat model on the configured Ollama server.

    Returns:
        The chat model, with temperature 0 to make its answers as repeatable as possible.
    """
    return ChatOllama(base_url=str(settings.ollama_base_url), model=settings.ollama_model, temperature=0)
