from langfuse import get_client
from langfuse.langchain import CallbackHandler

from research_agent.config import settings


def run_config() -> dict:
    """Builds the tracing settings for one graph run.

    With tracing on, LangGraph gives the Langfuse callback handler to every step and every
    model call in the run, so they all go into one trace.

    Returns:
        The callback handler and the run name when tracing is on, otherwise an empty dict.
    """
    if not tracing_enabled():
        return {}
    return {"callbacks": [CallbackHandler()], "run_name": "research"}


def tracing_enabled() -> bool:
    """Tells if Langfuse tracing is on.

    Returns:
        True when both Langfuse keys are set.
    """
    return bool(settings.langfuse_public_key and settings.langfuse_secret_key)


def flush() -> None:
    """Sends the traces that wait in memory.

    Call it before a short program, such as the CLI, exits. It does nothing when tracing is off.
    """
    if tracing_enabled():
        get_client().flush()
