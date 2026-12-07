"""DuckDuckGo-style metasearch through the `ddgs` library. Free, no API key, no server to run."""

from __future__ import annotations

from research_agent.models import SearchHit
from research_agent.search.base import SearchProvider


class DuckDuckGoProvider(SearchProvider):
    name = "duckduckgo"

    def __init__(self, timeout: float = 10.0):
        self.timeout = timeout

    def _search(self, query: str, max_results: int) -> list[SearchHit]:
        from ddgs import DDGS

        rows = DDGS(timeout=int(self.timeout)).text(query, max_results=max_results)
        return [
            SearchHit(url=r["href"], title=r.get("title", ""), snippet=r.get("body", ""), query=query)
            for r in rows
            if r.get("href")
        ]
