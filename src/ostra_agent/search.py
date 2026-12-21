import logging
import threading
import time
from http import HTTPStatus
from urllib.parse import urlsplit

import httpx
from ddgs import DDGS
from pydantic import BaseModel

from ostra_agent.config import settings

log = logging.getLogger(__name__)

DUCKDUCKGO_RETRIES = 2
DUCKDUCKGO_RETRY_DELAY_SECONDS = 2.0
_duckduckgo_lock = threading.Lock()


class SearchHit(BaseModel):
    """One web search result. `query` is the search that found it."""

    url: str
    title: str
    snippet: str = ""
    query: str = ""


def search_web(query: str, max_results: int) -> list[SearchHit]:
    """Tries each configured search provider in order.

    The function skips SearXNG when `SEARXNG_URL` is not set. When a provider fails or finds
    nothing, the function tries the next one.

    Args:
        query: The search query.
        max_results: The maximum number of results to return.

    Returns:
        The results of the first provider that finds something. Empty when every provider
        fails, so one bad query does not stop the whole run.
    """
    for name in settings.search_providers:
        if name == "searxng" and not settings.searxng_url:
            continue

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


def search_searxng(query: str, max_results: int) -> list[SearchHit]:
    """Searches with the JSON API of the configured SearXNG server.

    Args:
        query: The search query.
        max_results: The maximum number of results to return.

    Returns:
        The results that have an absolute http or https URL.

    Raises:
        RuntimeError: When SearXNG refuses JSON output.
        httpx.HTTPError: When the server cannot be reached or returns an error status.
    """
    response = httpx.get(
        str(settings.searxng_url).rstrip("/") + "/search",
        params={"q": query, "format": "json"},
        headers={"Accept": "application/json"},
        timeout=settings.search_timeout,
    )
    if response.status_code == HTTPStatus.FORBIDDEN:
        raise RuntimeError("SearXNG refused JSON; add json to search.formats in searxng/settings.yml")
    response.raise_for_status()

    hits = []
    for result in response.json().get("results", []):
        url = absolute_url(result.get("url") or "")
        if url:
            hits.append(
                SearchHit(
                    url=url,
                    title=result.get("title") or "",
                    snippet=result.get("content") or "",
                    query=query,
                )
            )
    return hits[:max_results]


def search_duckduckgo(query: str, max_results: int) -> list[SearchHit]:
    """Searches with the `ddgs` library.

    The graph runs the searches in parallel. A burst of requests makes the engines behind
    `ddgs` answer 429 or 403. Thus the function runs one search at a time and tries again
    after a short pause.

    Args:
        query: The search query.
        max_results: The maximum number of results to return.

    Returns:
        The results that have an absolute http or https URL.

    Raises:
        Exception: The error of the last attempt, when every attempt fails.
    """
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
        url = absolute_url(row.get("href") or "")
        if url:
            hits.append(
                SearchHit(url=url, title=row.get("title", ""), snippet=row.get("body", ""), query=query)
            )
    return hits[:max_results]


def absolute_url(url: str) -> str | None:
    """Checks that a search result links to a page the crawler can fetch.

    Some engines return their own redirect paths, such as "/go/v1/...", instead of the page
    URL. Without the engine's host such a path leads nowhere, so the result is dropped.

    Args:
        url: The URL of a search result.

    Returns:
        The URL as an absolute http or https URL ("//host/path" gets "https:"), or None when
        it has no host or another scheme.
    """
    url = url.strip()
    if url.startswith("//"):
        url = "https:" + url
    parts = urlsplit(url)
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        return None
    return url


PROVIDERS = {
    "searxng": search_searxng,
    "duckduckgo": search_duckduckgo,
}
