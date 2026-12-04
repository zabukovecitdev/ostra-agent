"""Web search backends.

GUESS: DuckDuckGo-style metasearch through the `ddgs` package, because it is
free and needs no API key. Swap in SearxNG, Tavily or Brave by passing another
`SearchFn` to `build_graph`.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from research_agent.models import SearchHit

log = logging.getLogger(__name__)

SearchFn = Callable[[str, int], list[SearchHit]]


def ddgs_search(query: str, max_results: int) -> list[SearchHit]:
    """Search the web with `ddgs`. Returns [] on failure so one bad query can't sink a run."""
    from ddgs import DDGS
    from ddgs.exceptions import DDGSException

    try:
        rows = DDGS().text(query, max_results=max_results)
    except DDGSException as exc:
        log.warning("search failed for %r: %s", query, exc)
        return []
    return [
        SearchHit(url=r["href"], title=r.get("title", ""), snippet=r.get("body", ""), query=query)
        for r in rows
        if r.get("href")
    ]
