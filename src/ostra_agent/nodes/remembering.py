from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from langchain_core.runnables import RunnableConfig
from langgraph.store.base import BaseStore

from ostra_agent.config import settings
from ostra_agent.memory import research_namespace
from ostra_agent.nodes.state import State


def remember(state: State, config: RunnableConfig, *, store: BaseStore) -> dict[str, Any]:
    """Saves the completed run in the long-term memory of the user.

    Args:
        state: The graph state. The step reads `topic`, `related_topics` and `resources`.
        config: The run configuration, with `user_id` and `thread_id`.
        store: The long-term memory. LangGraph supplies it.

    Returns:
        An empty update.
    """
    configurable = config.get("configurable", {})
    user_id = str(configurable.get("user_id") or settings.user_id)
    thread_id = str(configurable.get("thread_id") or uuid4())
    memory = {
        "topic": state["topic"],
        "related_topics": state.get("related_topics", []),
        "resources": [resource.model_dump() for resource in state.get("resources", [])],
        "created_at": datetime.now(UTC).isoformat(),
    }
    store.put(research_namespace(user_id), thread_id, memory)

    return {}
