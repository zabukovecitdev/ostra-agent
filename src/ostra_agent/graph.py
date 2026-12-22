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
    """Runs the whole research agent for one topic.

    Args:
        topic: What the user wants to learn about.
        max_links: The maximum number of links to return.

    Returns:
        The best resources for the topic, best first.
    """
    resources, _answer = research_run(topic, max_links)

    return resources


def research_run(topic: str, max_links: int = settings.max_links) -> tuple[list[Resource], Answer | None]:
    """Runs the research agent and returns the ranked links and the written answer.

    Args:
        topic: What the user wants to learn about.
        max_links: The maximum number of links to return.

    Returns:
        The ranked resources and the guide or summary when notes were available.
    """
    start: ResearchInput = {"topic": topic, "max_links": max_links}
    result = research_graph.invoke(start, config=new_run_config())
    resources: list[Resource] = result["resources"]
    answer: Answer | None = result.get("answer")

    return resources, answer


def new_run_config() -> RunnableConfig:
    """Builds the LangGraph config for one new run.

    Each run gets a new thread id. A run on an old thread would add its hits to the hits
    of the earlier run.

    Returns:
        The Langfuse tracing settings, a new thread id and the user id. The thread id
        is also the Langfuse session id.
    """
    run_id = str(uuid4())

    return {**run_config(run_id), "configurable": {"thread_id": run_id, "user_id": settings.user_id}}


def build_research_agent(
    checkpointer: BaseCheckpointSaver[str], store: BaseStore
) -> CompiledStateGraph[State, None, ResearchInput]:
    """Connects the steps from the nodes package into the research graph.

    The steps run in this order: expand_topics, plan, search (one per query, in parallel), rank,
    fetch_sources, extract_notes, write_answer, remember. The rank step waits until every search
    finishes. fetch_sources is a no-op when ostra-crawler is not configured. extract_notes skips
    pages that failed to fetch. write_answer skips when there are no notes.

    Args:
        checkpointer: Keeps the state of each run, by thread id.
        store: Keeps each user's past runs, read and written by the steps.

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


research_graph = build_research_agent(*open_memory())
