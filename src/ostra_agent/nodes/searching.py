from typing import Any
from urllib.parse import urlsplit, urlunsplit

from langgraph.types import Send

from ostra_agent import llm, search
from ostra_agent.config import settings
from ostra_agent.models import Resource, Selection
from ostra_agent.nodes.state import SearchTask, State
from ostra_agent.prompts import RANK_PROMPT_NAME
from ostra_agent.search import SearchHit

MAX_SNIPPET_LENGTH = 200


def send_to_search(state: State) -> list[Send]:
    """Starts one search step for each query. LangGraph runs them in parallel.

    Args:
        state: The graph state. The step reads `queries`.

    Returns:
        One `Send` for each query.
    """
    return [Send("search", {"query": query}) for query in state["queries"]]


def run_search(state: SearchTask) -> dict[str, Any]:
    """Searches the web for one query.

    Args:
        state: The input from `send_to_search`.

    Returns:
        The update for `hits` and `searched`. LangGraph adds the results of all searches.
    """
    query = state["query"]

    return {"hits": search.search_web(query, settings.results_per_query), "searched": [query]}


def rank(state: State) -> dict[str, Any]:
    """Asks the model to select the best search results.

    Args:
        state: The graph state. The step reads `topic`, `max_links` and `hits`.

    Returns:
        The update for `resources`, with the best result first.

    Raises:
        UserFacingError: If Langfuse or the gateway fails.
    """
    hits = _remove_duplicates(state.get("hits", []))
    if not hits:
        return {"resources": []}
    max_links = state["max_links"]
    selection = llm.ask(
        Selection,
        RANK_PROMPT_NAME,
        topic=state["topic"],
        candidates=_format_candidates(hits),
        k=max_links,
    )

    return {"resources": _to_resources(hits, selection)[:max_links]}


def _remove_duplicates(hits: list[SearchHit]) -> list[SearchHit]:
    """Keeps the first search result for each page.

    Args:
        hits: The search results.

    Returns:
        The search results without duplicate pages.
    """
    unique: dict[str, SearchHit] = {}
    for hit in hits:
        unique.setdefault(_page_key(hit.url), hit)

    return list(unique.values())


def _page_key(url: str) -> str:
    """Makes a key that is the same for all URLs of one page.

    Args:
        url: The URL of a search result.

    Returns:
        The URL without the scheme, "www.", the fragment and the last slash.
    """
    parts = urlsplit(url.strip())
    host = parts.netloc.lower().removeprefix("www.")

    return urlunsplit(("", host, parts.path.rstrip("/"), parts.query, ""))


def _format_candidates(hits: list[SearchHit]) -> str:
    """Writes the search results as numbered lines for the prompt.

    Args:
        hits: The search results.

    Returns:
        One line for each result.
    """
    return "\n".join(
        f"{index}. {hit.title} | {hit.url} | {hit.snippet[:MAX_SNIPPET_LENGTH]}"
        for index, hit in enumerate(hits)
    )


def _to_resources(hits: list[SearchHit], selection: Selection) -> list[Resource]:
    """Changes the selection of the model into resources.

    The model selects by index. Thus it cannot invent a URL.

    Args:
        hits: The search results that the model received.
        selection: The selection of the model.

    Returns:
        The selected resources. Incorrect and duplicate indexes are not included.
    """
    resources: dict[int, Resource] = {}
    for pick in selection.picks:
        if pick.index in resources or not 0 <= pick.index < len(hits):
            continue
        hit = hits[pick.index]
        resources[pick.index] = Resource(url=hit.url, title=hit.title, kind=pick.kind, reason=pick.reason)

    return list(resources.values())
