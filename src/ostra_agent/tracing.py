from langchain_core.runnables import RunnableConfig
from langfuse import Langfuse, get_client
from langfuse.langchain import CallbackHandler

from ostra_agent.config import settings


def start_langfuse() -> Langfuse:
    """Creates the Langfuse client from the settings.

    The settings come from the environment or from `.env`. Passing them here, and not leaving
    the `langfuse` package to read the environment itself, makes `.env` work outside Docker too.
    Langfuse keeps one client per public key, so calling this again reuses it.

    Returns:
        The Langfuse client.
    """
    return Langfuse(
        public_key=settings.langfuse_public_key,
        secret_key=settings.langfuse_secret_key.get_secret_value(),
        base_url=str(settings.langfuse_base_url).rstrip("/"),
    )


def run_config(run_id: str) -> RunnableConfig:
    """Builds the tracing settings for one graph run.

    LangGraph gives the Langfuse callback handler to every step and every model call in the
    run, so they all go into one trace.

    Args:
        run_id: The id of the run. It becomes the Langfuse session id of the trace.

    Returns:
        The callback handler, the run name, and the session id and tag of the trace.
    """
    start_langfuse()
    return {
        "callbacks": [CallbackHandler(public_key=settings.langfuse_public_key)],
        "run_name": "research",
        "metadata": {"langfuse_session_id": run_id, "langfuse_tags": ["ostra-agent"]},
    }


def flush() -> None:
    """Sends the traces that wait in memory.

    Call it before a short program, such as the CLI, exits.
    """
    get_client(public_key=settings.langfuse_public_key).flush()
