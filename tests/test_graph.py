from research_agent.config import Settings
from research_agent.graph import build_graph, dedupe, normalize_url
from research_agent.models import Pick, SearchHit, Selection


def hit(url: str, title: str = "t", query: str = "") -> SearchHit:
    return SearchHit(url=url, title=title, snippet="s", query=query)


class FakePlanner:
    def __init__(self, queries):
        self.queries = queries
        self.calls = []

    def __call__(self, topic, n):
        self.calls.append((topic, n))
        return self.queries


class FakeRanker:
    def __init__(self, picks):
        self.picks = picks
        self.seen_hits = None

    def __call__(self, topic, hits, k):
        self.seen_hits = hits
        return Selection(picks=self.picks)


def fake_search(results: dict[str, list[SearchHit]]):
    calls = []

    def search(query, max_results):
        calls.append(query)
        return results.get(query, [])[:max_results]

    search.calls = calls
    return search


def test_normalize_url_ignores_scheme_www_slash_and_fragment():
    assert normalize_url("https://www.Example.com/docs/#intro") == normalize_url("http://example.com/docs")


def test_dedupe_keeps_first_occurrence():
    hits = [hit("https://a.com/x", "first"), hit("http://www.a.com/x/", "second"), hit("https://b.com")]
    assert [h.title for h in dedupe(hits)] == ["first", "t"]


def test_graph_searches_topic_and_planned_queries_and_maps_picks():
    search = fake_search(
        {
            "langgraph": [hit("https://langchain-ai.github.io/langgraph/", "LangGraph docs")],
            "langgraph tutorial": [
                hit("https://example.com/tut", "Tutorial"),
                hit("https://www.langchain-ai.github.io/langgraph", "dup"),
            ],
        }
    )
    ranker = FakeRanker(
        [
            Pick(index=1, kind="tutorial", reason="Hands on"),
            Pick(index=0, kind="documentation", reason="Official"),
        ]
    )
    graph = build_graph(FakePlanner(["langgraph tutorial", "  "]), ranker, search, Settings())

    result = graph.invoke({"topic": "langgraph"})

    assert sorted(search.calls) == ["langgraph", "langgraph tutorial"]
    assert len(ranker.seen_hits) == 2  # duplicate removed before ranking
    assert [(r.title, r.kind) for r in result["resources"]] == [
        ("Tutorial", "tutorial"),
        ("LangGraph docs", "documentation"),
    ]


def test_graph_drops_invalid_and_repeated_indexes():
    search = fake_search({"x": [hit("https://a.com", "A"), hit("https://b.com", "B")]})
    ranker = FakeRanker(
        [
            Pick(index=7, kind="article", reason="made up"),
            Pick(index=-1, kind="article", reason="negative"),
            Pick(index=1, kind="article", reason="ok"),
            Pick(index=1, kind="article", reason="again"),
        ]
    )
    graph = build_graph(FakePlanner([]), ranker, search, Settings())

    resources = graph.invoke({"topic": "x"})["resources"]

    assert [r.url for r in resources] == ["https://b.com"]


def test_graph_respects_max_links_and_query_limit():
    hits = [hit(f"https://site{i}.com", f"S{i}") for i in range(5)]
    search = fake_search({"q": hits})
    ranker = FakeRanker([Pick(index=i, kind="other", reason="r") for i in range(5)])
    settings = Settings(num_queries=1, max_links=2)
    graph = build_graph(FakePlanner(["a", "b", "c"]), ranker, search, settings)

    resources = graph.invoke({"topic": "q"})["resources"]

    assert sorted(search.calls) == ["a", "q"]
    assert len(resources) == 2


def test_graph_returns_empty_without_calling_ranker_when_search_finds_nothing():
    ranker = FakeRanker([])
    graph = build_graph(FakePlanner(["nothing"]), ranker, fake_search({}), Settings())

    assert graph.invoke({"topic": "void"})["resources"] == []
    assert ranker.seen_hits is None
