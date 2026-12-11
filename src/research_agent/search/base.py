"""The interface every search backend implements."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable

from research_agent.models import SearchHit

# Anything the graph can call to search: a provider, the service, or a plain function in tests.
SearchFn = Callable[[str, int], list[SearchHit]]


class SearchError(Exception):
    """A provider could not answer: unreachable, bad response, blocked, and so on."""

    def __init__(self, provider: str, message: str):
        super().__init__(f"{provider}: {message}")
        self.provider = provider


class SearchProvider(ABC):
    """One web search backend.

    Subclasses implement `_search`. Callers use `search` (or call the provider directly),
    which only ever raises `SearchError`, so the service can treat every backend alike.
    """

    #: Short name used in config (`SEARCH_PROVIDERS`) and logs.
    name: str

    @abstractmethod
    def _search(self, query: str, max_results: int) -> list[SearchHit]:
        """Return up to `max_results` hits. Raise on failure; return [] when nothing matched."""

    def search(self, query: str, max_results: int) -> list[SearchHit]:
        try:
            hits = self._search(query, max_results)
        except SearchError:
            raise
        except Exception as exc:  # any backend bug or network error becomes a SearchError
            raise SearchError(self.name, f"{type(exc).__name__}: {exc}") from exc
        return [hit for hit in hits if hit.url][:max_results]

    def __call__(self, query: str, max_results: int) -> list[SearchHit]:
        return self.search(query, max_results)

    def close(self) -> None:  # noqa: B027 - optional hook, not abstract
        """Release any open connections. Default: nothing to release."""

    def __repr__(self) -> str:
        return f"{type(self).__name__}()"
