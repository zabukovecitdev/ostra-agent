from typing import Any

import pytest

from ostra_agent import graph, nodes
from ostra_agent.config import settings
from ostra_agent.crawler import Page
from ostra_agent.memory import research_namespace
from ostra_agent.models import Answer, NotesContent, Overview, Pick, RelatedTopics, SearchPlan, Selection
from ostra_agent.search import SearchHit


def hit(url, title="t"):
    return SearchHit(url=url, title=title, snippet="s")


def fake_agent(monkeypatch, queries, results, picks, related=()):
    """Replaces the model and the web search with fakes.

    Args:
        monkeypatch: The pytest fixture that undoes the change after the test.
        queries: The queries the fake plan returns.
        results: The search results for each query.
        picks: The picks the fake ranking returns.
        related: The related topics the fake model suggests.

    Returns:
        A dict that records the searched queries and the hits sent to ranking.
    """
    calls: dict[str, Any] = {"searched": [], "ranked_hits": None}

    def fake_ask(schema, prompt_name, **variables):
        if schema is RelatedTopics:
            return RelatedTopics(topics=list(related))
        if schema is SearchPlan:
            return SearchPlan(queries=queries)
        if schema is NotesContent:
            return NotesContent(summary="notes", key_points=[], steps=[], pitfalls=[])
        if schema is Answer:
            return Answer(
                format="summary",
                overview=Overview(text="summary", sources=[1]),
                steps=[],
                next_topics=[],
            )
        calls["ranked_hits"] = [
            line for line in variables["candidates"].splitlines() if " | https://" in line
        ]
        return Selection(picks=picks)

    def fake_search_web(query, max_results):
        calls["searched"].append(query)
        return results.get(query, [])[:max_results]

    monkeypatch.setattr(settings, "ostra_crawler_mcp_url", None)
    monkeypatch.setattr(nodes, "ask", fake_ask)
    monkeypatch.setattr(nodes, "search_web", fake_search_web)
    return calls


def test_searches_topic_and_planned_queries_and_maps_picks(monkeypatch):
    results = {
        "langgraph": [hit("https://langchain-ai.github.io/langgraph/", "LangGraph docs")],
        "langgraph tutorial": [
            hit("https://example.com/tut", "Tutorial"),
            hit("https://www.langchain-ai.github.io/langgraph", "dup"),
        ],
    }
    picks = [
        Pick(index=1, kind="tutorial", reason="Hands on"),
        Pick(index=0, kind="documentation", reason="Official"),
    ]
    calls = fake_agent(monkeypatch, ["langgraph tutorial", "  "], results, picks)

    resources = graph.research("langgraph", max_links=10)

    assert sorted(calls["searched"]) == ["langgraph", "langgraph tutorial"]
    assert len(calls["ranked_hits"]) == 2
    assert [(r.title, r.kind) for r in resources] == [
        ("Tutorial", "tutorial"),
        ("LangGraph docs", "documentation"),
    ]


def test_drops_invalid_and_repeated_indexes(monkeypatch):
    picks = [
        Pick(index=7, kind="article", reason="made up"),
        Pick(index=-1, kind="article", reason="negative"),
        Pick(index=1, kind="article", reason="ok"),
        Pick(index=1, kind="article", reason="again"),
    ]
    fake_agent(monkeypatch, [], {"x": [hit("https://a.com", "A"), hit("https://b.com", "B")]}, picks)

    resources = graph.research("x", max_links=10)

    assert [r.url for r in resources] == ["https://b.com"]


def test_respects_max_links_and_query_limit(monkeypatch):
    monkeypatch.setattr(settings, "num_queries", 1)
    hits = [hit(f"https://site{i}.com", f"S{i}") for i in range(5)]
    picks = [Pick(index=i, kind="other", reason="r") for i in range(5)]
    calls = fake_agent(monkeypatch, ["a", "b", "c"], {"q": hits}, picks)

    resources = graph.research("q", max_links=2)

    assert sorted(calls["searched"]) == ["a", "q"]
    assert len(resources) == 2


def test_returns_empty_without_ranking_when_search_finds_nothing(monkeypatch):
    calls = fake_agent(monkeypatch, ["nothing"], {}, [])

    assert graph.research("void", max_links=10) == []
    assert calls["ranked_hits"] is None


def test_searches_related_topics_too(monkeypatch):
    related = ["Kubernetes", " ", "docker", "Kubernetes"]
    calls = fake_agent(monkeypatch, ["docker tutorial"], {}, [], related=related)

    graph.research("Docker", max_links=10)

    assert sorted(calls["searched"]) == ["Docker", "Kubernetes", "docker tutorial"]


def test_limits_related_topics_and_can_turn_them_off(monkeypatch):
    monkeypatch.setattr(settings, "num_related_topics", 1)
    calls = fake_agent(monkeypatch, [], {}, [], related=["a", "b"])
    graph.research("x", max_links=10)
    assert sorted(calls["searched"]) == ["a", "x"]

    monkeypatch.setattr(settings, "num_related_topics", 0)
    calls = fake_agent(monkeypatch, [], {}, [], related=["a", "b"])
    graph.research("x", max_links=10)
    assert calls["searched"] == ["x"]


def test_searches_the_topic_alone_when_related_topics_fail(monkeypatch):
    calls = fake_agent(monkeypatch, ["x tutorial"], {}, [])

    working_ask = nodes.ask  # type: ignore[attr-defined]  # the fake from fake_agent()

    def ask_with_broken_related_topics(schema, prompt_name, **variables):
        if schema is RelatedTopics:
            raise ValueError("Invalid json output")
        return working_ask(schema, prompt_name, **variables)

    monkeypatch.setattr(nodes, "ask", ask_with_broken_related_topics)
    graph.research("x", max_links=10)

    assert sorted(calls["searched"]) == ["x", "x tutorial"]


def test_stops_when_the_gateway_fails_while_finding_related_topics(monkeypatch):
    fake_agent(monkeypatch, ["x tutorial"], {}, [])

    def gateway_paused(schema, prompt_name, **variables):
        raise RuntimeError("AI gateway unavailable, try again in a few seconds")

    monkeypatch.setattr(nodes, "ask", gateway_paused)

    with pytest.raises(RuntimeError, match="AI gateway unavailable"):
        graph.research("x", max_links=10)


def test_saves_each_run_as_a_memory_of_the_user(monkeypatch):
    monkeypatch.setattr(settings, "user_id", "user-42")
    results = {"langgraph": [hit("https://example.com/docs", "Docs")]}
    fake_agent(monkeypatch, [], results, [Pick(index=0, kind="documentation", reason="Official")], ["graphs"])

    graph.research("langgraph", max_links=10)

    store = graph.research_graph.store
    assert store is not None
    memories = store.search(research_namespace("user-42"))
    saved = [memory.value for memory in memories if memory.value["topic"] == "langgraph"]
    assert len(saved) == 1
    assert saved[0]["related_topics"] == ["graphs"]
    assert [resource["url"] for resource in saved[0]["resources"]] == ["https://example.com/docs"]
    assert store.search(research_namespace("someone-else")) == []


def test_fetches_pages_then_extracts_notes_with_crawler_configured(monkeypatch):
    monkeypatch.setattr(settings, "max_sources", 2)
    monkeypatch.setattr(settings, "max_parallel_fetches", 2)
    note_urls: list[str] = []

    def fake_fetch_page(url):
        return Page(url=url, done=True, status="completed", markdown=f"# {url}")

    results = {
        "rust": [
            hit("https://a.com/docs", "Docs"),
            hit("https://a.com/guide", "Guide"),
        ]
    }
    picks = [
        Pick(index=0, kind="documentation", reason="Official"),
        Pick(index=1, kind="tutorial", reason="Hands on"),
    ]
    fake_agent(monkeypatch, [], results, picks)
    # fake_agent clears the crawler URL; turn fetching back on for this path.
    monkeypatch.setattr(settings, "ostra_crawler_mcp_url", "http://ostra-crawler:8080/mcp")
    working_ask = nodes.ask  # type: ignore[attr-defined]

    def ask_and_record(schema, prompt_name, **variables):
        if schema is NotesContent:
            note_urls.append(str(variables["url"]))
            return NotesContent(
                summary=f"notes for {variables['title']}",
                key_points=["point"],
                steps=[],
                pitfalls=[],
            )
        return working_ask(schema, prompt_name, **variables)

    monkeypatch.setattr(nodes, "ask", ask_and_record)
    monkeypatch.setattr(nodes, "fetch_page", fake_fetch_page)

    result = graph.research_graph.invoke(
        {"topic": "rust", "max_links": 2},
        config=graph.new_run_config(),
    )

    assert [resource.url for resource in result["resources"]] == [
        "https://a.com/docs",
        "https://a.com/guide",
    ]
    assert [source.index for source in result["fetched_sources"]] == [1, 2]
    assert all(source.markdown.startswith("# ") for source in result["fetched_sources"])
    assert [notes.index for notes in result["page_notes"]] == [1, 2]
    assert [notes.summary for notes in result["page_notes"]] == ["notes for Docs", "notes for Guide"]
    assert sorted(note_urls) == ["https://a.com/docs", "https://a.com/guide"]
