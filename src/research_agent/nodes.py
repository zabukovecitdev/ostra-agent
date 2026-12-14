"""The steps of the agent, and the state they share. agents.py wires them together.

Each step is a plain function. It gets the current state (a dict) and returns
only the keys it wants to change. LangGraph merges that into the state and runs the next step.
The prompts are in prompts.py, and the shapes the model answers with are in models.py.
"""

import logging
import operator
from typing import Annotated, TypedDict
from urllib.parse import urlsplit, urlunsplit

from langgraph.types import Send

from research_agent.config import settings
from research_agent.llm import ask
from research_agent.models import RelatedTopics, Resource, SearchPlan, Selection
from research_agent.prompts import PLAN_PROMPT, RANK_PROMPT, RELATED_TOPICS_PROMPT
from research_agent.search import SearchHit, search_web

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


def expand_topics(state: State) -> dict:
    """Ask the model for topics worth learning alongside the one the user asked about."""
    topic = state["topic"]
    k = settings.num_related_topics
    if k <= 0:
        return {"related_topics": []}
    try:
        suggestions = ask(RelatedTopics, RELATED_TOPICS_PROMPT.format(topic=topic, k=k)).topics
    except Exception as error:  # related topics are extra: search the topic alone instead of failing
        log.warning("could not get related topics for %r: %s", topic, error)
        return {"related_topics": []}
    related = [t.strip() for t in suggestions]
    # Drop blanks and anything that repeats the topic itself; dict.fromkeys removes duplicates.
    related = [t for t in dict.fromkeys(related) if t and t.lower() != topic.lower()]
    return {"related_topics": related[:k]}


def plan(state: State) -> dict:
    """Ask the model which web searches to run, and search each related topic too."""
    topic = state["topic"]
    related = state.get("related_topics", [])
    k = settings.num_queries
    queries = [q.strip() for q in ask(SearchPlan, PLAN_PROMPT.format(topic=topic, k=k)).queries]
    queries = [q for q in queries if q][:k]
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
    hits = search_web(query, settings.results_per_query)
    return {"hits": hits, "searched": [query]}


def rank(state: State) -> dict:
    """Ask the model to pick the best results, and turn them into Resources."""
    hits = dedupe(state.get("hits", []))
    if not hits:
        return {"resources": []}

    max_links = state["max_links"]
    prompt = RANK_PROMPT.format(topic=state["topic"], candidates=format_candidates(hits), k=max_links)
    selection = ask(Selection, prompt)
    return {"resources": to_resources(hits, selection, max_links)}


# ---- Helpers for rank ----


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


def format_candidates(hits: list[SearchHit]) -> str:
    """One numbered line per search result, for the ranking prompt."""
    lines = []
    for index, hit in enumerate(hits):
        lines.append(f"{index}. {hit.title} | {hit.url} | {hit.snippet[:200]}")
    return "\n".join(lines)


def to_resources(hits: list[SearchHit], selection: Selection, max_links: int) -> list[Resource]:
    """Turn the model's picks into Resources.

    The model refers to results by their index, so it can't invent URLs.
    Indexes that are out of range or already used are skipped.
    """
    resources = []
    used = set()
    for pick in selection.picks:
        if pick.index in used or not 0 <= pick.index < len(hits):
            continue
        used.add(pick.index)
        hit = hits[pick.index]
        resources.append(Resource(url=hit.url, title=hit.title, kind=pick.kind, reason=pick.reason))
    return resources[:max_links]


def normalize_url(url: str) -> str:
    """Key used to spot duplicates: drop scheme, 'www.', fragment and trailing slash."""
    parts = urlsplit(url.strip())
    host = parts.netloc.lower().removeprefix("www.")
    return urlunsplit(("", host, parts.path.rstrip("/"), parts.query, ""))
