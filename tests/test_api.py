import json

from fastapi.testclient import TestClient

from research_agent.api import create_app
from research_agent.config import Settings
from research_agent.graph import build_graph
from research_agent.models import Pick, SearchHit, Selection


def parse_sse(body: str) -> list[tuple[str, dict]]:
    events = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((lines["event"], json.loads(lines["data"])))
    return events


def fake_graph_factory(seen_settings: list[Settings]):
    def search(query, max_results):
        return [SearchHit(url=f"https://{query.replace(' ', '-')}.example.com", title=query, query=query)]

    def ranker(topic, hits, k):
        return Selection(picks=[Pick(index=i, kind="article", reason="good") for i in range(len(hits))])

    def factory(settings):
        seen_settings.append(settings)
        return build_graph(lambda topic, n: ["a tutorial", "b docs"], ranker, search, settings)

    return factory


def test_stream_reports_progress_and_ends_with_results():
    seen: list[Settings] = []
    client = TestClient(create_app(fake_graph_factory(seen), Settings(max_links=10)))

    with client.stream("GET", "/research/stream", params={"topic": "rust", "max_links": 2}) as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        events = parse_sse(resp.read().decode())

    types = [e for e, _ in events]
    assert types == ["status", "plan", "status", "search", "search", "search", "status", "result", "done"]
    assert [d["stage"] for e, d in events if e == "status"] == ["planning", "searching", "ranking"]
    assert events[1][1]["queries"] == ["rust", "a tutorial", "b docs"]
    searches = [d for e, d in events if e == "search"]
    assert sorted(d["query"] for d in searches) == ["a tutorial", "b docs", "rust"]
    assert [d["done"] for d in searches] == [1, 2, 3] and all(d["total"] == 3 for d in searches)
    resources = events[-2][1]["resources"]
    assert len(resources) == 2  # max_links from the query string
    assert seen[0].max_links == 2


def test_stream_sends_error_event_when_graph_fails():
    def factory(settings):
        def planner(topic, n):
            raise ConnectionError("ollama unreachable")

        return build_graph(planner, lambda *a: Selection(picks=[]), lambda q, n: [], settings)

    client = TestClient(create_app(factory, Settings()))
    with client.stream("GET", "/research/stream", params={"topic": "x"}) as resp:
        events = parse_sse(resp.read().decode())

    assert [e for e, _ in events] == ["status", "error", "done"]
    assert "ollama unreachable" in events[1][1]["message"]


def test_stream_validates_parameters():
    client = TestClient(create_app(fake_graph_factory([]), Settings()))
    assert client.get("/research/stream").status_code == 422
    assert client.get("/research/stream", params={"topic": ""}).status_code == 422
    assert client.get("/research/stream", params={"topic": "x", "max_links": 0}).status_code == 422


def test_healthz():
    client = TestClient(create_app(fake_graph_factory([]), Settings()))
    assert client.get("/healthz").json() == {"status": "ok"}
