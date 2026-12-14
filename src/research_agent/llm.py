"""The Ollama chat model, shared by the steps that ask it something (topics, plan, rank)."""

from langchain_core.exceptions import OutputParserException
from langchain_ollama import ChatOllama
from pydantic import BaseModel, ValidationError

from research_agent import config

# The model is asked for JSON that matches a schema. Output that is cut off or off-schema is
# rare but fatal, so the call is tried this many times.
LLM_ATTEMPTS = 3


def get_model() -> ChatOllama:
    """The chat model on our Ollama server. temperature=0 makes its answers as repeatable as possible."""
    return ChatOllama(base_url=config.OLLAMA_BASE_URL, model=config.OLLAMA_MODEL, temperature=0)


def ask[T: BaseModel](schema: type[T], prompt: str) -> T:
    """Send `prompt` to the model and return its answer parsed into `schema`, retrying invalid output."""
    chain = (
        get_model()
        .with_structured_output(schema)
        .with_retry(
            retry_if_exception_type=(OutputParserException, ValidationError, ValueError),
            stop_after_attempt=LLM_ATTEMPTS,
            wait_exponential_jitter=False,  # waiting does not help invalid output; ask again right away
        )
    )
    return chain.invoke(prompt)
