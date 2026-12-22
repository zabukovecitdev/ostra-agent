from langchain_core.runnables import RunnableConfig
from langfuse import Langfuse, get_client
from langfuse.langchain import CallbackHandler

from ostra_agent.config import settings


def start_langfuse() -> Langfuse:
    """Gets the Langfuse client for the settings. Langfuse makes the client only one time.

    Returns:
        The Langfuse client.
    """
    return Langfuse(
        public_key=settings.langfuse_public_key,
        secret_key=settings.langfuse_secret_key.get_secret_value(),
        base_url=str(settings.langfuse_base_url).rstrip("/"),
    )


def run_config(run_id: str) -> RunnableConfig:
    """Makes the configuration that sends all steps of one run to one trace.

    Args:
        run_id: The id of the run. Langfuse uses it as the session id.

    Returns:
        The configuration for LangGraph.
    """
    start_langfuse()

    return {
        "callbacks": [CallbackHandler(public_key=settings.langfuse_public_key)],
        "run_name": "research",
        "metadata": {"langfuse_session_id": run_id, "langfuse_tags": ["ostra-agent"]},
    }


def flush() -> None:
    """Sends the traces that are still in memory. Call this function before the program stops."""
    get_client(public_key=settings.langfuse_public_key).flush()
