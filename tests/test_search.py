from typing import ClassVar

import httpx
import pytest

from ostra_agent import search
from ostra_agent.config import settings
from ostra_agent.search import SearchHit


def fake_httpx_get(response_status=200, json_body=None, text=None, error=None, seen=None):
    """Builds a replacement for `httpx.get` that returns a fixed response.

    Args:
        response_status: The HTTP status of the response.
        json_body: The JSON body of the response.
        text: The text body, used when `json_body` is None.
        error: The exception to raise instead of a response.
        seen: A dict that records the URL, parameters and timeout of the call.

    Returns:
        The replacement function.
    """

    def get(url, params=None, headers=None, timeout=None):
        if seen is not None:
            seen.update(url=url, params=params, timeout=timeout)
        if error:
            raise error
        request = httpx.Request("GET", url, params=params)
        if json_body is not None:
            return httpx.Response(response_status, json=json_body, request=request)
        return httpx.Response(response_status, text=text or "", request=request)

    return get


def test_searxng_queries_json_api_and_maps_results(monkeypatch):
    monkeypatch.setattr(settings, "searxng_url", "http://searxng:8080/")
    seen: dict[str, object] = {}
    body = {
        "results": [
            {"url": "https://a.com", "title": "A", "content": "about a"},
            {"title": "no url"},
            {"url": "https://b.com", "title": None, "content": None},
            {"url": "https://c.com", "title": "C"},
        ]
    }
    monkeypatch.setattr(httpx, "get", fake_httpx_get(json_body=body, seen=seen))

    hits = search.search_searxng("rust async", 2)

    assert seen["url"] == "http://searxng:8080/search"
    assert seen["params"] == {"q": "rust async", "format": "json"}
    assert [(h.url, h.title, h.snippet, h.query) for h in hits] == [
        ("https://a.com", "A", "about a", "rust async"),
        ("https://b.com", "", "", "rust async"),
    ]


def test_searxng_with_json_disabled_raises_a_helpful_error(monkeypatch):
    monkeypatch.setattr(settings, "searxng_url", "http://searxng:8080")
    monkeypatch.setattr(httpx, "get", fake_httpx_get(response_status=403))
    with pytest.raises(RuntimeError, match=r"search\.formats"):
        search.search_searxng("q", 5)


@pytest.mark.parametrize(
    "fake",
    [
        fake_httpx_get(response_status=500),
        fake_httpx_get(text="<html>"),
        fake_httpx_get(error=httpx.ConnectError("refused")),
    ],
    ids=["server-error", "not-json", "unreachable"],
)
def test_searxng_failures_raise(monkeypatch, fake):
    monkeypatch.setattr(settings, "searxng_url", "http://searxng:8080")
    monkeypatch.setattr(httpx, "get", fake)
    with pytest.raises((httpx.HTTPError, ValueError)):
        search.search_searxng("q", 5)


class FakeDDGS:
    rows: ClassVar[list[dict[str, str]]] = []

    def __init__(self, timeout=None):
        pass

    def text(self, query, max_results):
        return self.rows


def test_duckduckgo_maps_rows_and_skips_missing_urls(monkeypatch):
    FakeDDGS.rows = [{"href": "https://a.com", "title": "A", "body": "about a"}, {"title": "no url"}]
    monkeypatch.setattr(search, "DDGS", FakeDDGS)

    hits = search.search_duckduckgo("q", 5)

    assert [(h.url, h.title, h.snippet, h.query) for h in hits] == [("https://a.com", "A", "about a", "q")]


def hit(url):
    return SearchHit(url=url, title=url)


def use_providers(monkeypatch, order, **providers):
    """Sets the provider order and replaces the provider functions with fakes.

    Args:
        monkeypatch: The pytest fixture that undoes the change after the test.
        order: The provider names, in the order to try them.
        **providers: The result or the exception of each fake provider, by name.

    Returns:
        A list that records the names of the providers called.
    """
    calls = []

    def make_fake(name, result):
        def fake(query, max_results):
            calls.append(name)
            if isinstance(result, Exception):
                raise result
            return result

        return fake

    monkeypatch.setattr(settings, "search_providers", order)
    monkeypatch.setattr(settings, "searxng_url", "http://searxng:8080")
    monkeypatch.setattr(search, "PROVIDERS", {name: make_fake(name, r) for name, r in providers.items()})
    return calls


def test_uses_first_provider_when_it_has_results(monkeypatch):
    calls = use_providers(
        monkeypatch,
        ["searxng", "duckduckgo"],
        searxng=[hit("https://a.com")],
        duckduckgo=[hit("https://b.com")],
    )
    assert [h.url for h in search.search_web("q", 5)] == ["https://a.com"]
    assert calls == ["searxng"]


@pytest.mark.parametrize("first", [RuntimeError("down"), []], ids=["error", "no-results"])
def test_falls_back_on_error_or_no_results(monkeypatch, first):
    calls = use_providers(
        monkeypatch, ["searxng", "duckduckgo"], searxng=first, duckduckgo=[hit("https://b.com")]
    )
    assert [h.url for h in search.search_web("q", 5)] == ["https://b.com"]
    assert calls == ["searxng", "duckduckgo"]


def test_returns_empty_when_every_provider_fails(monkeypatch):
    use_providers(monkeypatch, ["searxng", "duckduckgo"], searxng=RuntimeError("x"), duckduckgo=[])
    assert search.search_web("q", 5) == []


def test_skips_searxng_without_url(monkeypatch):
    calls = use_providers(
        monkeypatch, ["searxng", "duckduckgo"], searxng=[hit("https://a.com")], duckduckgo=[]
    )
    monkeypatch.setattr(settings, "searxng_url", None)
    search.search_web("q", 5)
    assert calls == ["duckduckgo"]


def test_respects_configured_order(monkeypatch):
    calls = use_providers(
        monkeypatch, ["duckduckgo", "searxng"], searxng=[hit("https://a.com")], duckduckgo=[]
    )
    search.search_web("q", 5)
    assert calls == ["duckduckgo", "searxng"]


def test_duckduckgo_retries_a_failed_search(monkeypatch):
    attempts = []

    class FlakyDDGS(FakeDDGS):
        def text(self, query, max_results):
            attempts.append(query)
            if len(attempts) == 1:
                raise RuntimeError("202 Ratelimit")
            return [{"href": "https://a.com", "title": "A"}]

    monkeypatch.setattr(search, "DDGS", FlakyDDGS)
    monkeypatch.setattr(search, "DUCKDUCKGO_RETRY_DELAY_SECONDS", 0)

    assert [h.url for h in search.search_duckduckgo("q", 5)] == ["https://a.com"]
    assert attempts == ["q", "q"]


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://a.com/x", "https://a.com/x"),
        (" http://a.com ", "http://a.com"),
        ("//a.com/x", None),
        ("https://a.com", "https://a.com"),
        ("/go/v1/AbVlyoo6i1W0aymVqAGzZt3AR5tMO5l4PPYv", None),
        ("go/v1/abc", None),
        ("javascript:alert(1)", None),
        ("ftp://a.com/file", None),
        ("https://", None),
        ("", None),
    ],
)
def test_absolute_url(url, expected):
    assert search.absolute_url(url) == expected


def test_searxng_drops_relative_redirect_urls(monkeypatch):
    monkeypatch.setattr(settings, "searxng_url", "http://searxng:8080")
    body = {"results": [{"url": "/go/v1/abc", "title": "T"}, {"url": "https://a.com", "title": "A"}]}
    monkeypatch.setattr(httpx, "get", fake_httpx_get(json_body=body))

    assert [h.url for h in search.search_searxng("q", 5)] == ["https://a.com"]


def test_duckduckgo_drops_relative_redirect_urls(monkeypatch):
    FakeDDGS.rows = [{"href": "/go/v1/abc", "title": "T"}, {"href": "https://a.com", "title": "A"}]
    monkeypatch.setattr(search, "DDGS", FakeDDGS)

    assert [h.url for h in search.search_duckduckgo("q", 5)] == ["https://a.com"]
