"""The agent itself, as a LangGraph graph:

    START -> plan -> search (one per query, in parallel) -> rank -> END

Each step is a plain function. It gets the current state (a dict) and returns
only the keys it wants to change. LangGraph merges that into the state and runs the next step.
"""

import logging
import operator
from typing import Annotated, TypedDict
from urllib.parse import urlsplit, urlunsplit

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from research_agent import config
from research_agent.llm import pick_best, pick_related_topics, plan_queries
from research_agent.models import Resource, SearchHit
from research_agent.search import search_web
from research_agent.tracing import run_config

log = logging.getLogger(__name__)


class State(TypedDict):
    """Everything the graph knows during one run."""

    topic: str  # input: what to learn about
    max_links: int  # input: how many links to return
    related_topics: list[str]  # written by expand_topics: topics worth learning alongside `topic`
    queries: list[str]  # written by plan
    hits: Annotated[list[SearchHit], operator.add]
    searched: Annotated[list[str], operator.add]  # queries that finished, used for progress updates
    resources: list[Resource]  # written by rank: the final answer


# ---- Helpers ----


def normalize_url(url: str) -> str:
    """Key used to spot duplicates: drop scheme, 'www.', fragment and trailing slash."""
    parts = urlsplit(url.strip())
    host = parts.netloc.lower().removeprefix("www.")
    return urlunsplit(("", host, parts.path.rstrip("/"), parts.query, ""))


def dedupe(hits: list[SearchHit]) -> list[SearchHit]:
    """Remove results that point to the same page, keeping the first one."""
    seen = set()
    unique = []
    for hit in hits:
        key = normalize_url(hit.url)
        if key not in seen:
            seen.add(key)
            unique.append(hit)
    return unique


def expand_topics(state: State) -> dict:
    """Ask the model for topics worth learning alongside the one the user asked about."""
    topic = state["topic"]
    if config.NUM_RELATED_TOPICS <= 0:
        return {"related_topics": []}
    try:
        suggestions = pick_related_topics(topic, config.NUM_RELATED_TOPICS)
    except Exception as error:  # related topics are extra: search the topic alone instead of failing
        log.warning("could not get related topics for %r: %s", topic, error)
        return {"related_topics": []}
    related = [t.strip() for t in suggestions]
    # Drop blanks and anything that repeats the topic itself; dict.fromkeys removes duplicates.
    related = [t for t in dict.fromkeys(related) if t and t.lower() != topic.lower()]
    return {"related_topics": related[: config.NUM_RELATED_TOPICS]}


def plan(state: State) -> dict:
    """Ask the model which web searches to run, and search each related topic too."""
    topic = state["topic"]
    related = state.get("related_topics", [])
    queries = [q.strip() for q in plan_queries(topic, config.NUM_QUERIES)]
    queries = [q for q in queries if q][: config.NUM_QUERIES]
    # Always search the plain topic too, in case the model's queries are off.
    # dict.fromkeys removes duplicates and keeps the order.
    return {"queries": list(dict.fromkeys([topic, *queries, *related]))}


def send_to_search(state: State) -> list[Send]:
    """Start one "search" step per query. LangGraph runs them in parallel."""
    # Send("search", data) means: run the search step with `data` as its input.
    return [Send("search", {"query": query}) for query in state["queries"]]


def run_search(task: dict) -> dict:
    """Search the web for one query. `task` is the dict given to Send above."""
    query = task["query"]
    hits = search_web(query, config.RESULTS_PER_QUERY)
    return {"hits": hits, "searched": [query]}


def rank(state: State) -> dict:
    """Ask the model to pick the best results, and turn them into Resources."""
    hits = dedupe(state.get("hits", []))
    if not hits:
        return {"resources": []}

    max_links = state["max_links"]
    selection = pick_best(state["topic"], hits, max_links)

    resources = []
    used = set()
    for pick in selection.picks:
        # The model refers to results by their index, so it can't invent URLs.
        # Skip indexes that are out of range or already used.
        if pick.index in used or not 0 <= pick.index < len(hits):
            continue
        used.add(pick.index)
        hit = hits[pick.index]
        resources.append(Resource(url=hit.url, title=hit.title, kind=pick.kind, reason=pick.reason))
    return {"resources": resources[:max_links]}


# ---- Wire the steps together ----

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
graph = builder.compile()


def research(topic: str, max_links: int = config.MAX_LINKS) -> list[Resource]:
    """Run the whole agent and return the best links for `topic`."""
    # run_config() adds Langfuse tracing when it is set up (see tracing.py), otherwise it is empty.
    result = graph.invoke({"topic": topic, "max_links": max_links}, config=run_config())
    return result["resources"]
