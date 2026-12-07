"""SearXNG, a self-hosted metasearch engine, through its JSON API.

The instance must allow the JSON format (`search.formats: [html, json]` in settings.yml).
See `searxng/settings.yml` in this repository.
"""

from __future__ import annotations

import httpx

from research_agent.models import SearchHit
from research_agent.search.base import SearchError, SearchProvider


class SearXNGProvider(SearchProvider):
    name = "searxng"

    def __init__(self, base_url: str, timeout: float = 10.0, client: httpx.Client | None = None):
        self.base_url = base_url.rstrip("/")
        self._client = client or httpx.Client(timeout=timeout, headers={"Accept": "application/json"})

    def _search(self, query: str, max_results: int) -> list[SearchHit]:
        resp = self._client.get(f"{self.base_url}/search", params={"q": query, "format": "json"})
        if resp.status_code == 403:
            raise SearchError(
                self.name, "JSON format is disabled; add json to search.formats in settings.yml"
            )
        resp.raise_for_status()
        try:
            results = resp.json().get("results", [])
        except ValueError as exc:
            raise SearchError(self.name, "response is not JSON") from exc
        return [
            SearchHit(url=r["url"], title=r.get("title") or "", snippet=r.get("content") or "", query=query)
            for r in results
            if r.get("url")
        ]

    def close(self) -> None:
        self._client.close()

    def __repr__(self) -> str:
        return f"SearXNGProvider({self.base_url!r})"
