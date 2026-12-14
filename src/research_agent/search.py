"""Web search.

There are two backends, one function each:

- `search_searxng`: our self-hosted SearXNG server (the default).
- `search_duckduckgo`: DuckDuckGo-style search through the `ddgs` library, as a fallback.

`search_web` tries them in the order given by `settings.search_providers` and returns
the first non-empty result. To add a backend, write one more function and add it to `PROVIDERS`.
"""

import logging
import threading
import time

import httpx
from ddgs import DDGS
from pydantic import BaseModel

from research_agent.config import settings

log = logging.getLogger(__name__)

# The graph runs the searches in parallel. A burst of requests makes the engines behind `ddgs`
# answer 429/403, so DuckDuckGo searches run one at a time and are retried after a short pause.
DUCKDUCKGO_RETRIES = 2
DUCKDUCKGO_RETRY_DELAY_SECONDS = 2.0
_duckduckgo_lock = threading.Lock()


class SearchHit(BaseModel):
    """One raw web search result."""

    url: str
    title: str
    snippet: str = ""
    query: str = ""


def search_searxng(query: str, max_results: int) -> list[SearchHit]:
    """Search with SearXNG's JSON API. Raises an error if the server is down or misconfigured."""
    response = httpx.get(
        str(settings.searxng_url).rstrip("/") + "/search",
        params={"q": query, "format": "json"},
        headers={"Accept": "application/json"},
        timeout=settings.search_timeout,
    )
    if response.status_code == 403:
        raise RuntimeError("SearXNG refused JSON; add json to search.formats in searxng/settings.yml")
    response.raise_for_status()

    hits = []
    for result in response.json().get("results", []):
        if result.get("url"):
            hits.append(
                SearchHit(
                    url=result["url"],
                    title=result.get("title") or "",
                    snippet=result.get("content") or "",
                    query=query,
                )
            )
    return hits[:max_results]


def search_duckduckgo(query: str, max_results: int) -> list[SearchHit]:
    """Search with the `ddgs` library. Raises an error if the search is blocked or fails."""
    with _duckduckgo_lock:
        for attempt in range(DUCKDUCKGO_RETRIES + 1):
            if attempt:
                time.sleep(DUCKDUCKGO_RETRY_DELAY_SECONDS * attempt)
            try:
                rows = DDGS(timeout=int(settings.search_timeout)).text(query, max_results=max_results)
                break
            except Exception as error:
                if attempt == DUCKDUCKGO_RETRIES:
                    raise
                log.info("duckduckgo failed for %r, retrying: %s", query, error)

    hits = []
    for row in rows:
        if row.get("href"):
            hits.append(
                SearchHit(
                    url=row["href"], title=row.get("title", ""), snippet=row.get("body", ""), query=query
                )
            )
    return hits[:max_results]


# The function each SEARCH_PROVIDERS name calls. Keep the keys in step with `SearchProvider` in config.py.
PROVIDERS = {
    "searxng": search_searxng,
    "duckduckgo": search_duckduckgo,
}


def search_web(query: str, max_results: int) -> list[SearchHit]:
    """Try each configured backend in order and return the first one that finds something.

    Returns [] when every backend fails, so one bad query can't stop the whole run.
    """
    for name in settings.search_providers:
        if name == "searxng" and not settings.searxng_url:
            continue  # SearXNG is not set up, for example a local run without Docker

        search = PROVIDERS[name]
        try:
            hits = search(query, max_results)
        except Exception as error:
            log.warning("%s failed for %r, trying the next provider: %s", name, query, error)
            continue

        if hits:
            return hits
        log.info("%s found nothing for %r, trying the next provider", name, query)

    log.warning("every search provider failed or found nothing for %r", query)
    return []
