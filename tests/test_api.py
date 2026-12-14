import json

import pytest
from fastapi.testclient import TestClient

from research_agent import graph
from research_agent.api import app
from research_agent.rank import Pick, Selection
from research_agent.search import SearchHit

client = TestClient(app)


def parse_sse(body):
    events = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((lines["event"], json.loads(lines["data"])))
    return events


@pytest.fixture
def fake_agent(monkeypatch):
    """Replace the model and the search so the API runs without Ollama or the network."""

    def fake_search_web(query, max_results):
        return [SearchHit(url=f"https://{query.replace(' ', '-')}.example.com", title=query, query=query)]

    def fake_pick_best(topic, hits, k):
        return Selection(picks=[Pick(index=i, kind="article", reason="good") for i in range(len(hits))])

    monkeypatch.setattr(graph, "pick_related_topics", lambda topic, k: ["tokio"])
    monkeypatch.setattr(graph, "plan_queries", lambda topic, n: ["a tutorial", "b docs"])
    monkeypatch.setattr(graph, "search_web", fake_search_web)
    monkeypatch.setattr(graph, "pick_best", fake_pick_best)


def test_stream_reports_progress_and_ends_with_results(fake_agent):
    with client.stream("GET", "/research/stream", params={"topic": "rust", "max_links": 2}) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        events = parse_sse(response.read().decode())

    types = [event for event, _ in events]
    assert types == [
        *["status", "topics", "status", "plan", "status"],
        *["search", "search", "search", "search", "status", "result", "done"],
    ]
    assert [data["stage"] for event, data in events if event == "status"] == [
        "exploring",
        "planning",
        "searching",
        "ranking",
    ]
    assert events[1][1] == {"related": ["tokio"]}
    assert events[3][1]["queries"] == ["rust", "a tutorial", "b docs", "tokio"]
    searches = [data for event, data in events if event == "search"]
    assert sorted(data["query"] for data in searches) == ["a tutorial", "b docs", "rust", "tokio"]
    assert [data["done"] for data in searches] == [1, 2, 3, 4]
    assert all(data["total"] == 4 for data in searches)
    assert len(events[-2][1]["resources"]) == 2  # max_links from the query string


def test_stream_sends_error_event_when_the_model_fails(monkeypatch):
    def broken_model(topic, n):
        raise ConnectionError("ollama unreachable")

    monkeypatch.setattr(graph, "pick_related_topics", broken_model)
    monkeypatch.setattr(graph, "plan_queries", broken_model)

    with client.stream("GET", "/research/stream", params={"topic": "x"}) as response:
        events = parse_sse(response.read().decode())

    # A failed related-topics call is skipped; the run fails at plan.
    assert [event for event, _ in events] == ["status", "topics", "status", "error", "done"]
    assert events[1][1] == {"related": []}
    assert "ollama unreachable" in events[3][1]["message"]


def test_stream_validates_parameters():
    assert client.get("/research/stream").status_code == 422
    assert client.get("/research/stream", params={"topic": ""}).status_code == 422
    assert client.get("/research/stream", params={"topic": "x", "max_links": 0}).status_code == 422


def test_healthz():
    assert client.get("/healthz").json() == {"status": "ok"}
