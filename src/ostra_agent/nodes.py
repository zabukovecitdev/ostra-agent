import logging
import operator
from datetime import UTC, datetime
from typing import Annotated, Any, TypedDict
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

from langchain_core.runnables import RunnableConfig
from langgraph.store.base import BaseStore
from langgraph.types import Send

from ostra_agent.config import settings
from ostra_agent.llm import BAD_ANSWER_ERRORS, ask
from ostra_agent.memory import research_namespace
from ostra_agent.models import RelatedTopics, Resource, SearchPlan, Selection
from ostra_agent.prompts import PLAN_PROMPT_NAME, RANK_PROMPT_NAME, RELATED_TOPICS_PROMPT_NAME
from ostra_agent.search import SearchHit, search_web

log = logging.getLogger(__name__)

# Related topics should be varied, so this step lets the model be more creative.
# The other steps use temperature 0 for repeatable answers.
RELATED_TOPICS_TEMPERATURE = 0.8


class ResearchInput(TypedDict):
    """What a run starts with: the topic and how many links to return."""

    topic: str
    max_links: int


class State(TypedDict):
    """The values the graph steps share. Each step returns the keys it changes."""

    topic: str
    max_links: int
    related_topics: list[str]
    queries: list[str]
    hits: Annotated[list[SearchHit], operator.add]
    searched: Annotated[list[str], operator.add]
    resources: list[Resource]


class SearchTask(TypedDict):
    """The input of one parallel search.

    `send_to_search` builds one of these per query.
    """

    query: str


def expand_topics(state: State) -> dict[str, Any]:
    """Asks the model for topics to learn together with the topic of the user.

    Related topics are optional. When the model's answer cannot be parsed, the step logs a
    warning and the agent searches the topic alone. When Langfuse or the gateway fails, the run stops.

    Args:
        state: The graph state. The step reads `topic`.

    Returns:
        The update for `related_topics`: unique, non-blank topics that do not repeat the topic.
    """
    topic = state["topic"]
    k = settings.num_related_topics
    if k <= 0:
        return {"related_topics": []}
    try:
        suggestions = ask(
            RelatedTopics,
            RELATED_TOPICS_PROMPT_NAME,
            temperature=RELATED_TOPICS_TEMPERATURE,
            topic=topic,
            k=k,
        ).topics
    except BAD_ANSWER_ERRORS as error:
        log.warning("could not get related topics for %r: %s", topic, error)
        return {"related_topics": []}
    related = [t.strip() for t in suggestions]
    related = [t for t in dict.fromkeys(related) if t and t.lower() != topic.lower()]
    return {"related_topics": related[:k]}


def plan(state: State) -> dict[str, Any]:
    """Asks the model which web searches to run.

    The plan always includes the plain topic, in case the model's queries are wrong,
    and each related topic.

    Args:
        state: The graph state. The step reads `topic` and `related_topics`.

    Returns:
        The update for `queries`: unique queries, in order.
    """
    topic = state["topic"]
    related = state.get("related_topics", [])
    k = settings.num_queries
    queries = [q.strip() for q in ask(SearchPlan, PLAN_PROMPT_NAME, topic=topic, k=k).queries]
    queries = [q for q in queries if q][:k]
    return {"queries": list(dict.fromkeys([topic, *queries, *related]))}


def send_to_search(state: State) -> list[Send]:
    """Starts one search step per query. LangGraph runs them in parallel.

    Args:
        state: The graph state. The step reads `queries`.

    Returns:
        One `Send` to the search step for each query.
    """
    return [Send("search", {"query": query}) for query in state["queries"]]


def run_search(state: SearchTask) -> dict[str, Any]:
    """Searches the web for one query.

    Args:
        state: The input from `send_to_search`, with the key `query`.

    Returns:
        The update for `hits` and `searched`. LangGraph adds them to the values of the other searches.
    """
    query = state["query"]
    hits = search_web(query, settings.results_per_query)
    return {"hits": hits, "searched": [query]}


def rank(state: State) -> dict[str, Any]:
    """Asks the model to pick the best search results.

    Args:
        state: The graph state. The step reads `topic`, `max_links` and `hits`.

    Returns:
        The update for `resources`: the picked results, best first. Empty when there are no hits.
    """
    hits = dedupe(state.get("hits", []))
    if not hits:
        return {"resources": []}

    max_links = state["max_links"]
    candidates = format_candidates(hits)
    selection = ask(Selection, RANK_PROMPT_NAME, topic=state["topic"], candidates=candidates, k=max_links)
    return {"resources": to_resources(hits, selection, max_links)}


def remember(state: State, config: RunnableConfig, *, store: BaseStore) -> dict[str, Any]:
    """Saves the finished run in the store, under the user it belongs to.

    Args:
        state: The graph state. The step reads `topic`, `related_topics` and `resources`.
        config: The run config, with `user_id` and `thread_id` under `configurable`.
        store: The long-term memory, injected by LangGraph.

    Returns:
        No state update.
    """
    configurable = config.get("configurable") or {}
    user_id = str(configurable.get("user_id") or settings.user_id)
    thread_id = configurable.get("thread_id")
    if not isinstance(thread_id, str) or not thread_id:
        thread_id = str(uuid4())
    memory = {
        "topic": state["topic"],
        "related_topics": state.get("related_topics", []),
        "resources": [resource.model_dump() for resource in state.get("resources", [])],
        "created_at": datetime.now(UTC).isoformat(),
    }
    store.put(research_namespace(user_id), thread_id, memory)
    return {}


def dedupe(hits: list[SearchHit]) -> list[SearchHit]:
    """Removes results that point to the same page.

    Args:
        hits: The search results, in order.

    Returns:
        The results with the first result for each page only.
    """
    seen = set()
    unique = []
    for hit in hits:
        key = normalize_url(hit.url)
        if key not in seen:
            seen.add(key)
            unique.append(hit)
    return unique


def format_candidates(hits: list[SearchHit]) -> str:
    """Writes the search results as numbered lines for the ranking prompt.

    Args:
        hits: The search results.

    Returns:
        One line per result: index, title, URL and the first 200 characters of the snippet.
    """
    lines = []
    for index, hit in enumerate(hits):
        lines.append(f"{index}. {hit.title} | {hit.url} | {hit.snippet[:200]}")
    return "\n".join(lines)


def to_resources(hits: list[SearchHit], selection: Selection, max_links: int) -> list[Resource]:
    """Turns the model's picks into resources.

    The model refers to results by their index, so it cannot invent URLs.
    The function skips indexes that are out of range or already used.

    Args:
        hits: The search results the model saw.
        selection: The model's picks.
        max_links: The maximum number of resources to return.

    Returns:
        The picked resources, in the model's order.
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
    """Makes a key that finds duplicate pages.

    Args:
        url: The URL of a search result.

    Returns:
        The URL without scheme, "www.", fragment and trailing slash, with a lowercase host.
    """
    parts = urlsplit(url.strip())
    host = parts.netloc.lower().removeprefix("www.")
    return urlunsplit(("", host, parts.path.rstrip("/"), parts.query, ""))
