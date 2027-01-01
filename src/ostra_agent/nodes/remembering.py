from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from langchain_core.runnables import RunnableConfig
from langgraph.store.base import BaseStore

from ostra_agent.config import settings
from ostra_agent.models import ResearchRun
from ostra_agent.nodes.state import State
from ostra_agent.threads import save_run


def remember(state: State, config: RunnableConfig, *, store: BaseStore) -> dict[str, Any]:
    """Saves the completed run in its research thread.

    Args:
        state: The graph state. The step reads the topics, the links, the pages and the answer.
        config: The run configuration, with `user_id`, `thread_id` and `research_thread_id`.
        store: The long-term memory. LangGraph supplies it.

    Returns:
        An empty update.
    """
    configurable = config.get("configurable", {})
    user_id = str(configurable.get("user_id") or settings.user_id)
    run_id = str(configurable.get("thread_id") or uuid4())
    research_thread_id = str(configurable.get("research_thread_id") or run_id)
    run = ResearchRun(
        id=run_id,
        topic=state["topic"],
        related_topics=state.get("related_topics", []),
        resources=state.get("resources", []),
        fetched_sources=state.get("fetched_sources", []),
        answer=state.get("answer"),
        created_at=datetime.now(UTC),
    )
    save_run(store, user_id, research_thread_id, run)

    return {}
