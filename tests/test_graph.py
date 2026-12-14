"""Graph tests. The model and the web search are replaced with fakes using pytest's
`monkeypatch`, so these tests need neither Ollama nor the network."""

from research_agent import config, graph
from research_agent.models import Pick, SearchHit, Selection


def hit(url, title="t"):
    return SearchHit(url=url, title=title, snippet="s")


def fake_agent(monkeypatch, queries, results, picks, related=()):
    """Replace the model and the search. Returns a dict that records what was called."""
    calls = {"searched": [], "ranked_hits": None}

    def fake_pick_related_topics(topic, k):
        return list(related)

    def fake_plan_queries(topic, n):
        return queries

    def fake_search_web(query, max_results):
        calls["searched"].append(query)
        return results.get(query, [])[:max_results]

    def fake_pick_best(topic, hits, k):
        calls["ranked_hits"] = hits
        return Selection(picks=picks)

    monkeypatch.setattr(graph, "pick_related_topics", fake_pick_related_topics)
    monkeypatch.setattr(graph, "plan_queries", fake_plan_queries)
    monkeypatch.setattr(graph, "search_web", fake_search_web)
    monkeypatch.setattr(graph, "pick_best", fake_pick_best)
    return calls


def test_normalize_url_ignores_scheme_www_slash_and_fragment():
    assert graph.normalize_url("https://www.Example.com/docs/#intro") == graph.normalize_url(
        "http://example.com/docs"
    )


def test_dedupe_keeps_first_occurrence():
    hits = [hit("https://a.com/x", "first"), hit("http://www.a.com/x/", "second"), hit("https://b.com")]
    assert [h.title for h in graph.dedupe(hits)] == ["first", "t"]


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
    assert len(calls["ranked_hits"]) == 2  # duplicate removed before ranking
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
    monkeypatch.setattr(config, "NUM_QUERIES", 1)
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

    # Blanks, repeats and the topic itself are dropped from the related topics.
    assert sorted(calls["searched"]) == ["Docker", "Kubernetes", "docker tutorial"]


def test_limits_related_topics_and_can_turn_them_off(monkeypatch):
    monkeypatch.setattr(config, "NUM_RELATED_TOPICS", 1)
    calls = fake_agent(monkeypatch, [], {}, [], related=["a", "b"])
    graph.research("x", max_links=10)
    assert sorted(calls["searched"]) == ["a", "x"]

    monkeypatch.setattr(config, "NUM_RELATED_TOPICS", 0)
    calls = fake_agent(monkeypatch, [], {}, [], related=["a", "b"])
    graph.research("x", max_links=10)
    assert calls["searched"] == ["x"]


def test_searches_the_topic_alone_when_related_topics_fail(monkeypatch):
    calls = fake_agent(monkeypatch, ["x tutorial"], {}, [])

    def broken_pick_related_topics(topic, k):
        raise ValueError("Invalid json output")

    monkeypatch.setattr(graph, "pick_related_topics", broken_pick_related_topics)
    graph.research("x", max_links=10)

    assert sorted(calls["searched"]) == ["x", "x tutorial"]
