import ddgs
import httpx
import pytest
from ddgs.exceptions import DDGSException

from research_agent.config import Settings
from research_agent.models import SearchHit
from research_agent.search import (
    DuckDuckGoProvider,
    SearchError,
    SearchProvider,
    SearchService,
    SearXNGProvider,
    build_search_service,
)

# ---- DuckDuckGo ----


class FakeDDGS:
    rows: list = []
    error: Exception | None = None

    def __init__(self, timeout=None):
        pass

    def text(self, query, max_results):
        if self.error:
            raise self.error
        return self.rows


def test_duckduckgo_maps_rows_and_skips_missing_urls(monkeypatch):
    FakeDDGS.rows = [{"href": "https://a.com", "title": "A", "body": "about a"}, {"title": "no url"}]
    FakeDDGS.error = None
    monkeypatch.setattr(ddgs, "DDGS", FakeDDGS)

    hits = DuckDuckGoProvider().search("q", 5)

    assert [(h.url, h.title, h.snippet, h.query) for h in hits] == [("https://a.com", "A", "about a", "q")]


def test_duckduckgo_error_becomes_search_error(monkeypatch):
    FakeDDGS.error = DDGSException("blocked")
    monkeypatch.setattr(ddgs, "DDGS", FakeDDGS)
    with pytest.raises(SearchError, match="duckduckgo"):
        DuckDuckGoProvider().search("q", 5)


# ---- SearXNG ----


def searxng(handler) -> SearXNGProvider:
    return SearXNGProvider(
        "http://searxng:8080/", client=httpx.Client(transport=httpx.MockTransport(handler))
    )


def test_searxng_queries_json_api_and_maps_results():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = request.url
        return httpx.Response(
            200,
            json={
                "results": [
                    {"url": "https://a.com", "title": "A", "content": "about a"},
                    {"title": "no url"},
                    {"url": "https://b.com", "title": None, "content": None},
                    {"url": "https://c.com", "title": "C"},
                ]
            },
        )

    hits = searxng(handler).search("rust async", 2)

    assert seen["url"].path == "/search"
    assert dict(seen["url"].params) == {"q": "rust async", "format": "json"}
    assert [(h.url, h.title, h.snippet, h.query) for h in hits] == [
        ("https://a.com", "A", "about a", "rust async"),
        ("https://b.com", "", "", "rust async"),
    ]


def test_searxng_with_json_disabled_raises_a_helpful_error():
    with pytest.raises(SearchError, match="search.formats"):
        searxng(lambda r: httpx.Response(403)).search("q", 5)


@pytest.mark.parametrize(
    "handler",
    [
        lambda r: httpx.Response(500),
        lambda r: httpx.Response(200, text="<html>"),
        lambda r: (_ for _ in ()).throw(httpx.ConnectError("refused")),
    ],
    ids=["server-error", "not-json", "unreachable"],
)
def test_searxng_failures_become_search_errors(handler):
    with pytest.raises(SearchError, match="searxng"):
        searxng(handler).search("q", 5)


# ---- Service and factory ----


class StubProvider(SearchProvider):
    def __init__(self, name, hits=None, error=None):
        self.name, self.hits, self.error, self.calls = name, hits or [], error, []

    def _search(self, query, max_results):
        self.calls.append(query)
        if self.error:
            raise self.error
        return self.hits


def hit(url):
    return SearchHit(url=url, title=url)


def test_service_uses_first_provider_when_it_has_results():
    first, second = StubProvider("a", [hit("https://a.com")]), StubProvider("b", [hit("https://b.com")])
    assert [h.url for h in SearchService([first, second])("q", 5)] == ["https://a.com"]
    assert second.calls == []


@pytest.mark.parametrize("failing", [StubProvider("a", error=RuntimeError("down")), StubProvider("a")])
def test_service_falls_back_on_error_or_no_results(failing):
    backup = StubProvider("b", [hit("https://b.com")])
    assert [h.url for h in SearchService([failing, backup])("q", 5)] == ["https://b.com"]
    assert failing.calls == backup.calls == ["q"]


def test_service_returns_empty_when_every_provider_fails():
    service = SearchService([StubProvider("a", error=SearchError("a", "x")), StubProvider("b")])
    assert service("q", 5) == []


def test_provider_caps_results_at_max_results():
    provider = StubProvider("a", [hit(f"https://{i}.com") for i in range(5)])
    assert len(provider.search("q", 3)) == 3


def test_factory_default_order_is_searxng_then_duckduckgo():
    service = build_search_service(Settings(searxng_url="http://searxng:8080"))
    assert [type(p) for p in service.providers] == [SearXNGProvider, DuckDuckGoProvider]
    assert service.providers[0].base_url == "http://searxng:8080"


def test_factory_skips_searxng_without_url():
    assert [p.name for p in build_search_service(Settings()).providers] == ["duckduckgo"]


def test_factory_respects_configured_order_and_rejects_unknown_names():
    settings = Settings(search_providers=("duckduckgo", "searxng"), searxng_url="http://s")
    assert [p.name for p in build_search_service(settings).providers] == ["duckduckgo", "searxng"]
    with pytest.raises(ValueError, match="bing"):
        build_search_service(Settings(search_providers=("bing",)))
    with pytest.raises(ValueError, match="no search provider"):
        build_search_service(Settings(search_providers=("searxng",)))


def test_settings_read_search_env(monkeypatch):
    monkeypatch.setenv("SEARCH_PROVIDERS", " DuckDuckGo , searxng ")
    monkeypatch.setenv("SEARXNG_URL", "http://searxng:8080")
    monkeypatch.setenv("SEARCH_TIMEOUT", "4.5")
    s = Settings.from_env()
    assert (s.search_providers, s.searxng_url, s.search_timeout) == (
        ("duckduckgo", "searxng"),
        "http://searxng:8080",
        4.5,
    )
