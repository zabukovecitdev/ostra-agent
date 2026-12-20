from ostra_agent.config import settings
from ostra_agent.crawler import Page
from ostra_agent.models import RelatedTopics, Resource, SearchPlan, Selection
from ostra_agent.nodes import (
    dedupe,
    expand_topics,
    fetch_sources,
    format_candidates,
    normalize_url,
    pages_to_fetch,
    plan,
    rank,
    read_ranked_page,
)
from ostra_agent.search import SearchHit


def hit(url, title="t"):
    return SearchHit(url=url, title=title, snippet="s")


def resource(url, title="t", kind="article"):
    return Resource(url=url, title=title, kind=kind, reason="good")


def test_expand_topics_asks_for_related_topics(fake_model, monkeypatch):
    monkeypatch.setattr(settings, "num_related_topics", 2)
    model = fake_model(RelatedTopics(topics=["Kubernetes", "cgroups"]))

    assert expand_topics({"topic": "Docker"}) == {"related_topics": ["Kubernetes", "cgroups"]}
    assert model.schema is RelatedTopics
    assert model.prompt == "related-topics\ntopic: Docker\nk: 2"


def test_plan_asks_for_a_search_plan(fake_model):
    model = fake_model(SearchPlan(queries=["a", "b"]))

    assert plan({"topic": "rust"})["queries"] == ["rust", "a", "b"]
    assert model.schema is SearchPlan
    assert model.prompt.startswith("plan-queries\ntopic: rust\n")


def test_rank_puts_candidates_in_the_prompt(fake_model):
    model = fake_model(Selection(picks=[]))

    hits = [SearchHit(url="https://x.dev", title="X docs", snippet="about x")]
    rank({"topic": "x", "max_links": 5, "hits": hits})

    assert model.schema is Selection
    assert model.prompt.startswith("rank-results\ntopic: x\n")
    assert "0. X docs | https://x.dev | about x" in model.prompt
    assert model.prompt.endswith("k: 5")


def test_format_candidates_truncates_snippets():
    out = format_candidates([SearchHit(url="u", title="t", snippet="y" * 500)])
    assert out.count("y") == 200


def test_normalize_url_ignores_scheme_www_slash_and_fragment():
    assert normalize_url("https://www.Example.com/docs/#intro") == normalize_url("http://example.com/docs")


def test_dedupe_keeps_first_occurrence():
    hits = [hit("https://a.com/x", "first"), hit("http://www.a.com/x/", "second"), hit("https://b.com")]
    assert [h.title for h in dedupe(hits)] == ["first", "t"]


def test_pages_to_fetch_skips_videos_and_keeps_ranked_indexes():
    resources = [
        resource("https://a.com", "A", "article"),
        resource("https://b.com", "B", "video"),
        resource("https://c.com", "C", "tutorial"),
        resource("https://d.com", "D", "documentation"),
    ]

    assert [(index, item.url) for index, item in pages_to_fetch(resources, max_sources=2)] == [
        (1, "https://a.com"),
        (3, "https://c.com"),
    ]


def test_fetch_sources_skips_when_crawler_url_is_unset(monkeypatch):
    monkeypatch.setattr(settings, "ostra_crawler_mcp_url", None)

    assert fetch_sources({"resources": [resource("https://a.com")]}) == {"fetched_sources": []}


def test_fetch_sources_skips_when_only_videos_remain(monkeypatch):
    monkeypatch.setattr(settings, "ostra_crawler_mcp_url", "http://ostra-crawler:8080/mcp")

    assert fetch_sources({"resources": [resource("https://a.com", kind="video")]}) == {"fetched_sources": []}


def test_fetch_sources_reads_pages_and_keeps_going_on_failure(monkeypatch):
    monkeypatch.setattr(settings, "ostra_crawler_mcp_url", "http://ostra-crawler:8080/mcp")
    monkeypatch.setattr(settings, "max_sources", 3)
    monkeypatch.setattr(settings, "max_parallel_fetches", 2)
    calls: list[str] = []

    def fake_fetch_page(url):
        calls.append(url)
        if url.endswith("/bad"):
            raise RuntimeError("crawl down")
        if url.endswith("/slow"):
            return Page(url=url, done=False)
        return Page(url=url, done=True, status="completed", markdown=f"# {url}")

    monkeypatch.setattr("ostra_agent.nodes.fetch_page", fake_fetch_page)

    resources = [
        resource("https://a.com/ok", "OK"),
        resource("https://a.com/video", "Video", "video"),
        resource("https://a.com/bad", "Bad"),
        resource("https://a.com/slow", "Slow"),
    ]
    result = fetch_sources({"resources": resources})["fetched_sources"]

    assert [source.index for source in result] == [1, 3, 4]
    assert result[0].markdown == "# https://a.com/ok"
    assert result[0].error == ""
    assert result[1].error == "crawl down"
    assert result[1].markdown == ""
    assert result[2].error == "Page was not ready in time"
    assert calls.count("https://a.com/slow") == 2


def test_read_ranked_page_retries_once_then_keeps_a_failed_status(monkeypatch):
    pages = iter(
        [
            Page(url="https://a.com", done=False),
            Page(url="https://a.com", done=True, status="failed", error="Not found."),
        ]
    )
    monkeypatch.setattr("ostra_agent.nodes.fetch_page", lambda url: next(pages))

    source = read_ranked_page(2, resource("https://a.com", "A"))

    assert source.index == 2
    assert source.error == "Not found."
    assert source.markdown == ""


def test_read_ranked_page_uses_fallback_when_exception_message_is_empty(monkeypatch):
    def fake_fetch_page(url):
        raise TimeoutError()

    monkeypatch.setattr("ostra_agent.nodes.fetch_page", fake_fetch_page)

    source = read_ranked_page(1, resource("https://a.com", "A"))

    assert source.error == "TimeoutError"
    assert source.markdown == ""
