from uuid import uuid4

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from research_agent.config import settings
from research_agent.models import Resource
from research_agent.nodes import State, expand_topics, plan, rank, run_search, send_to_search
from research_agent.tracing import run_config


def research(topic: str, max_links: int = settings.max_links) -> list[Resource]:
    """Runs the whole research agent for one topic.

    Args:
        topic: What the user wants to learn about.
        max_links: The maximum number of links to return.

    Returns:
        The best resources for the topic, best first.
    """
    result = research_graph.invoke({"topic": topic, "max_links": max_links}, config=new_run_config())
    return result["resources"]


def new_run_config() -> dict:
    """Builds the LangGraph config for one new run.

    Each run gets a new thread id. A run on an old thread would add its hits to the hits
    of the earlier run.

    Returns:
        The Langfuse tracing settings, if tracing is on, and a new thread id. The thread id
        is also the Langfuse session id.
    """
    run_id = str(uuid4())
    return {**run_config(run_id), "configurable": {"thread_id": run_id}}


def build_research_agent() -> CompiledStateGraph:
    """Connects the steps from nodes.py into the research graph.

    The steps run in this order: expand_topics, plan, search (one per query, in parallel), rank.
    The rank step waits until every search finishes.

    Returns:
        The compiled graph, with an in-memory checkpointer.
    """
    builder = StateGraph(State)
    builder.add_node("expand_topics", expand_topics)
    builder.add_node("plan", plan)
    builder.add_node("search", run_search)
    builder.add_node("rank", rank)
    builder.add_edge(START, "expand_topics")
    builder.add_edge("expand_topics", "plan")
    builder.add_conditional_edges("plan", send_to_search, ["search"])
    builder.add_edge("search", "rank")
    builder.add_edge("rank", END)
    return builder.compile(checkpointer=MemorySaver())


research_graph = build_research_agent()
