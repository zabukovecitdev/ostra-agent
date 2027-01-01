from uuid import uuid4

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.store.base import BaseStore

from ostra_agent.config import settings
from ostra_agent.memory import open_memory
from ostra_agent.models import Answer, Resource
from ostra_agent.nodes.answering import write_answer
from ostra_agent.nodes.planning import expand_topics, plan
from ostra_agent.nodes.reading import extract_notes, fetch_sources
from ostra_agent.nodes.remembering import remember
from ostra_agent.nodes.searching import rank, run_search, send_to_search
from ostra_agent.nodes.state import ResearchInput, SearchTask, State
from ostra_agent.tracing import run_config


def research(topic: str, max_links: int = settings.max_links) -> list[Resource]:
    """Runs the agent for one topic and returns only the links.

    Args:
        topic: The topic of the user.
        max_links: The maximum number of links to return.

    Returns:
        The links, with the best link first.
    """
    resources, _answer = research_run(topic, max_links)

    return resources


def research_run(topic: str, max_links: int = settings.max_links) -> tuple[list[Resource], Answer | None]:
    """Runs the agent for one topic.

    Args:
        topic: The topic of the user.
        max_links: The maximum number of links to return.

    Returns:
        The links, and the guide or summary. The second value is None if there is no answer.
    """
    start: ResearchInput = {"topic": topic, "max_links": max_links}
    result = research_graph.invoke(start, config=new_run_config())
    resources: list[Resource] = result["resources"]
    answer: Answer | None = result.get("answer")

    return resources, answer


def new_run_config(research_thread_id: str | None = None) -> RunnableConfig:
    """Makes the configuration for one new run.

    LangGraph uses `thread_id` for the checkpoints. Each run has a new one. Thus it does not get the
    search results of an earlier run. `research_thread_id` is the thread that the user sees.

    Args:
        research_thread_id: The thread of the user for this run. None starts a new thread.

    Returns:
        The configuration, with tracing, the thread id and the user id.
    """
    run_id = str(uuid4())
    configurable = {
        "thread_id": run_id,
        "user_id": settings.user_id,
        "research_thread_id": research_thread_id or run_id,
    }

    return {**run_config(run_id), "configurable": configurable}


def build_research_agent(
    checkpointer: BaseCheckpointSaver[str], store: BaseStore
) -> CompiledStateGraph[State, None, ResearchInput]:
    """Connects the steps from the nodes package into the research graph.

    Args:
        checkpointer: Keeps the state of each run.
        store: Keeps the completed runs of each user.

    Returns:
        The compiled graph.
    """
    builder = StateGraph(State, input_schema=ResearchInput)
    builder.add_node("expand_topics", expand_topics)
    builder.add_node("plan", plan)
    builder.add_node("search", run_search, input_schema=SearchTask)
    builder.add_node("rank", rank)
    builder.add_node("fetch_sources", fetch_sources)
    builder.add_node("extract_notes", extract_notes)
    builder.add_node("write_answer", write_answer)
    builder.add_node("remember", remember)
    builder.add_edge(START, "expand_topics")
    builder.add_edge("expand_topics", "plan")
    builder.add_conditional_edges("plan", send_to_search, ["search"])
    builder.add_edge("search", "rank")
    builder.add_edge("rank", "fetch_sources")
    builder.add_edge("fetch_sources", "extract_notes")
    builder.add_edge("extract_notes", "write_answer")
    builder.add_edge("write_answer", "remember")
    builder.add_edge("remember", END)

    return builder.compile(checkpointer=checkpointer, store=store)


research_checkpointer, research_store = open_memory()
research_graph = build_research_agent(research_checkpointer, research_store)
