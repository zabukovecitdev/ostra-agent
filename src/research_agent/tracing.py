"""Optional tracing with Langfuse (https://langfuse.com).

When LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are set, every run of the graph is sent to
Langfuse: each step (plan, search, rank), each model call with its prompt, answer and timing.
When they are not set, nothing changes and nothing is sent.

Usage:

    graph.invoke(state, config=run_config())
    graph.stream(state, config=run_config())
"""

from langfuse import get_client
from langfuse.langchain import CallbackHandler

from research_agent.config import settings


def tracing_enabled() -> bool:
    """True when both Langfuse keys are set."""
    return bool(settings.langfuse_public_key and settings.langfuse_secret_key)


def run_config() -> dict:
    """Extra settings for one graph run.

    With tracing on, this adds Langfuse's callback handler. LangGraph passes it on to every
    step and every model call inside the run, so they all end up in one trace.
    """
    if not tracing_enabled():
        return {}
    return {"callbacks": [CallbackHandler()], "run_name": "research"}


def flush() -> None:
    """Send any traces still waiting in memory. Call it before a short program (the CLI) exits."""
    if tracing_enabled():
        get_client().flush()
