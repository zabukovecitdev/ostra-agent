"""The agents, as LangGraph graphs. The research agent:

    START -> expand_topics -> plan -> search (one per query, in parallel) -> rank -> END

The steps and the state they share live in nodes.py; this file only wires them together.
"""

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from research_agent import config
from research_agent.models import Resource
from research_agent.nodes import State, expand_topics, plan, rank, run_search, send_to_search
from research_agent.tracing import run_config


def research(topic: str, max_links: int = config.MAX_LINKS) -> list[Resource]:
    """Run the whole agent and return the best links for `topic`."""
    # run_config() adds Langfuse tracing when it is set up (see tracing.py), otherwise it is empty.
    result = research_graph.invoke({"topic": topic, "max_links": max_links}, config=run_config())
    return result["resources"]


def build_research_agent() -> CompiledStateGraph:
    """Wire the steps from nodes.py into the research agent's compiled graph."""
    builder = StateGraph(State)
    builder.add_node("expand_topics", expand_topics)
    builder.add_node("plan", plan)
    builder.add_node("search", run_search)
    builder.add_node("rank", rank)
    builder.add_edge(START, "expand_topics")
    builder.add_edge("expand_topics", "plan")  # plan needs the related topics
    builder.add_conditional_edges("plan", send_to_search, ["search"])
    builder.add_edge("search", "rank")  # rank waits until every search has finished
    builder.add_edge("rank", END)
    return builder.compile()


research_graph = build_research_agent()
