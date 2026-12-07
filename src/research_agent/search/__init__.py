"""Web search: providers behind one interface, and a service that falls back between them.

The default order is SearXNG (self-hosted) first, then DuckDuckGo through the `ddgs` library.
"""

from research_agent.search.base import SearchError, SearchFn, SearchProvider
from research_agent.search.duckduckgo import DuckDuckGoProvider
from research_agent.search.searxng import SearXNGProvider
from research_agent.search.service import PROVIDERS, SearchService, build_search_service

__all__ = [
    "PROVIDERS",
    "DuckDuckGoProvider",
    "SearXNGProvider",
    "SearchError",
    "SearchFn",
    "SearchProvider",
    "SearchService",
    "build_search_service",
]
