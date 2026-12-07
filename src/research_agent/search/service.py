"""Builds the configured providers and runs a query through them in order."""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence

from research_agent.config import Settings
from research_agent.models import SearchHit
from research_agent.search.base import SearchError, SearchProvider
from research_agent.search.duckduckgo import DuckDuckGoProvider
from research_agent.search.searxng import SearXNGProvider

log = logging.getLogger(__name__)


class SearchService:
    """Tries each provider in order and returns the first non-empty result.

    A provider that errors or finds nothing hands the query to the next one. If every
    provider fails the result is [], so one bad query can't sink a whole run.
    """

    def __init__(self, providers: Sequence[SearchProvider]):
        if not providers:
            raise ValueError("SearchService needs at least one provider")
        self.providers = list(providers)

    def search(self, query: str, max_results: int) -> list[SearchHit]:
        for provider in self.providers:
            try:
                hits = provider.search(query, max_results)
            except SearchError as exc:
                log.warning("search failed for %r, trying the next provider: %s", query, exc)
                continue
            if hits:
                return hits
            log.info("%s found nothing for %r, trying the next provider", provider.name, query)
        log.warning("every search provider failed or found nothing for %r", query)
        return []

    def __call__(self, query: str, max_results: int) -> list[SearchHit]:
        return self.search(query, max_results)

    def close(self) -> None:
        for provider in self.providers:
            provider.close()

    def __repr__(self) -> str:
        return f"SearchService({self.providers!r})"


def _searxng(settings: Settings) -> SearchProvider | None:
    if not settings.searxng_url:
        log.info("SEARXNG_URL is not set, skipping SearXNG")
        return None
    return SearXNGProvider(settings.searxng_url, timeout=settings.search_timeout)


def _duckduckgo(settings: Settings) -> SearchProvider | None:
    return DuckDuckGoProvider(timeout=settings.search_timeout)


#: Provider name -> factory. A factory returns None when the provider isn't configured.
PROVIDERS: dict[str, Callable[[Settings], SearchProvider | None]] = {
    "searxng": _searxng,
    "duckduckgo": _duckduckgo,
}


def build_search_service(settings: Settings | None = None) -> SearchService:
    """Build providers in the order of `settings.search_providers` (default: searxng, duckduckgo)."""
    settings = settings or Settings.from_env()
    providers: list[SearchProvider] = []
    for name in settings.search_providers:
        factory = PROVIDERS.get(name)
        if factory is None:
            raise ValueError(f"unknown search provider {name!r}; choose from {', '.join(PROVIDERS)}")
        provider = factory(settings)
        if provider is not None:
            providers.append(provider)
    if not providers:
        raise ValueError("no search provider is configured; check SEARCH_PROVIDERS and SEARXNG_URL")
    log.info("search providers: %s", ", ".join(p.name for p in providers))
    return SearchService(providers)
