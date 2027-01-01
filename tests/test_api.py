import json
import re

import httpx2
import openai
import pytest
from fastapi.testclient import TestClient

from ostra_agent import crawler, llm, search
from ostra_agent.api import _custom_events, app
from ostra_agent.config import settings
from ostra_agent.crawler import Page
from ostra_agent.errors import UserFacingError
from ostra_agent.models import (
    Answer,
    GuideStep,
    NotesContent,
    Overview,
    Pick,
    RelatedTopics,
    SearchPlan,
    Selection,
)
from ostra_agent.search import SearchHit

client = TestClient(app)


def parse_sse(body):
    events = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((lines["event"], json.loads(lines["data"])))

    return events


def test_custom_events_forwards_successful_read_with_markdown():
    events = [
        (event.event, event.data)
        for event in _custom_events(
            {
                "event": "read",
                "index": 2,
                "url": "https://example.com/ok",
                "ok": True,
                "done": 1,
                "total": 3,
                "markdown": "# Full crawled page",
                "error": "",
            }
        )
    ]

    assert events == [
        (
            "read",
            {
                "index": 2,
                "url": "https://example.com/ok",
                "ok": True,
                "done": 1,
                "total": 3,
                "markdown": "# Full crawled page",
                "error": "",
            },
        )
    ]


def test_custom_events_forwards_failed_read_with_error():
    events = [
        (event.event, event.data)
        for event in _custom_events(
            {
                "event": "read",
                "index": 1,
                "url": "https://example.com/bad",
                "ok": False,
                "done": 2,
                "total": 2,
                "markdown": "",
                "error": "timeout",
            }
        )
    ]

    assert events == [
        (
            "read",
            {
                "index": 1,
                "url": "https://example.com/bad",
                "ok": False,
                "done": 2,
                "total": 2,
                "markdown": "",
                "error": "timeout",
            },
        )
    ]


@pytest.fixture
def fake_agent(monkeypatch):
    """Replaces the model and the web search, so the API runs without Ollama or the network.

    Args:
        monkeypatch: The pytest fixture that undoes the change after the test.
    """

    def fake_search_web(query, max_results):
        return [SearchHit(url=f"https://{query.replace(' ', '-')}.example.com", title=query, query=query)]

    def fake_ask(schema, prompt_name, **variables):
        if schema is RelatedTopics:
            return RelatedTopics(topics=["tokio"])
        if schema is SearchPlan:
            return SearchPlan(queries=["a tutorial", "b docs"])
        if schema is NotesContent:
            return NotesContent(summary="short notes", key_points=["a"], steps=[], pitfalls=[])
        if schema is Answer:
            topic = str(variables.get("topic", ""))
            indexes = [int(match) for match in re.findall(r"\[(\d+)\]", str(variables.get("notes", "")))]
            cite = indexes[:1]
            if "learn" in topic.lower() or "how to" in topic.lower():
                return Answer(
                    format="guide",
                    overview=Overview(text="A short guide.", sources=[*cite, 99]),
                    steps=[
                        GuideStep(title="One", explanation="First.", try_this="", sources=cite),
                        GuideStep(title="Two", explanation="Second.", try_this="", sources=cite),
                        GuideStep(title="Three", explanation="Third.", try_this="", sources=[*cite, 99]),
                    ],
                    next_topics=[],
                )

            return Answer(
                format="summary",
                overview=Overview(
                    text="Tokio is an async runtime. It runs futures on a thread pool. "
                    "Most Rust async apps use it.",
                    sources=[*cite, 99],
                ),
                steps=[],
                next_topics=["related"],
            )

        return Selection(picks=[Pick(index=i, kind="article", reason="good") for i in range(4)])

    monkeypatch.setattr(llm, "ask", fake_ask)
    monkeypatch.setattr(search, "search_web", fake_search_web)


def test_stream_reports_progress_and_ends_with_results(fake_agent, monkeypatch):
    monkeypatch.setattr(settings, "ostra_crawler_mcp_url", None)

    with client.stream("GET", "/research/stream", params={"topic": "rust", "max_links": 2}) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        events = parse_sse(response.read().decode())

    types = [event for event, _ in events]
    assert types == [
        *["status", "topics", "status", "plan", "status"],
        *["search", "search", "search", "search", "status", "result", "thread", "done"],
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
    assert len(events[-3][1]["resources"]) == 2
    assert "read" not in types
    assert "answer" not in types
    assert "writing" not in [data.get("stage") for event, data in events if event == "status"]


def test_stream_reads_ranked_pages_when_crawler_is_configured(fake_agent, monkeypatch):
    monkeypatch.setattr(settings, "ostra_crawler_mcp_url", "http://ostra-crawler:8080/mcp")
    monkeypatch.setattr(settings, "max_sources", 2)
    monkeypatch.setattr(settings, "max_parallel_fetches", 2)
    monkeypatch.setattr(settings, "max_page_chars", 10)
    full_markdown = "abcdefghijklmnop"
    assert len(full_markdown) > settings.max_page_chars

    def fake_fetch_page(url):
        if "tutorial" in url:
            raise RuntimeError("timeout")

        return Page(url=url, done=True, status="completed", markdown=full_markdown)

    monkeypatch.setattr(crawler, "fetch_page", fake_fetch_page)

    with client.stream("GET", "/research/stream", params={"topic": "rust", "max_links": 2}) as response:
        events = parse_sse(response.read().decode())

    types = [event for event, _ in events]
    assert types[0] == "status"
    assert "result" in types
    assert "read" in types
    assert types.index("result") < types.index("read")
    assert types.index("read") < types.index("done")
    assert [data["stage"] for event, data in events if event == "status"] == [
        "exploring",
        "planning",
        "searching",
        "ranking",
        "reading",
        "writing",
    ]
    assert "answer" in types
    assert types.index("result") < types.index("answer")
    assert types.index("answer") < types.index("done")
    answer = next(data for event, data in events if event == "answer")
    assert answer["format"] == "summary"
    assert answer["overview"]["sources"]
    assert set(answer["overview"]["sources"]) <= {1, 2}
    result = next(data for event, data in events if event == "result")
    assert len(result["resources"]) == 2
    status_reading_at = next(
        i for i, (event, data) in enumerate(events) if event == "status" and data.get("stage") == "reading"
    )
    assert types.index("result") < status_reading_at
    reads = [data for event, data in events if event == "read"]
    assert len(reads) == 2
    assert {data["total"] for data in reads} == {2}
    assert sorted(data["done"] for data in reads) == [1, 2]
    assert {data["index"] for data in reads} == {1, 2}
    for data in reads:
        assert result["resources"][data["index"] - 1]["url"] == data["url"]
    assert sum(1 for data in reads if data["ok"]) == 1
    assert sum(1 for data in reads if not data["ok"]) == 1
    ok_reads = [data for data in reads if data["ok"]]
    bad_reads = [data for data in reads if not data["ok"]]
    assert len(ok_reads) == 1
    assert ok_reads[0]["markdown"] == full_markdown
    assert len(ok_reads[0]["markdown"]) > settings.max_page_chars
    assert ok_reads[0]["error"] == ""
    assert bad_reads[0]["markdown"] == ""
    assert bad_reads[0]["error"] == "timeout"
    assert events[-1] == ("done", {})


def test_stream_skips_reading_status_when_rank_returns_only_videos(fake_agent, monkeypatch):
    monkeypatch.setattr(settings, "ostra_crawler_mcp_url", "http://ostra-crawler:8080/mcp")

    def fake_ask(schema, prompt_name, **variables):
        if schema is RelatedTopics:
            return RelatedTopics(topics=["tokio"])
        if schema is SearchPlan:
            return SearchPlan(queries=["a tutorial", "b docs"])

        return Selection(picks=[Pick(index=i, kind="video", reason="watch") for i in range(4)])

    monkeypatch.setattr(llm, "ask", fake_ask)
    monkeypatch.setattr(crawler, "fetch_page", lambda url: Page(url=url, done=True, markdown="# no"))

    with client.stream("GET", "/research/stream", params={"topic": "rust", "max_links": 2}) as response:
        events = parse_sse(response.read().decode())

    assert [data["stage"] for event, data in events if event == "status"] == [
        "exploring",
        "planning",
        "searching",
        "ranking",
    ]
    assert "read" not in [event for event, _ in events]
    assert len(next(data for event, data in events if event == "result")["resources"]) == 2


def test_stream_sends_error_event_when_the_model_fails(monkeypatch):
    def broken_model(schema, prompt_name, **variables):
        raise ConnectionError("gateway unreachable")

    monkeypatch.setattr(llm, "ask", broken_model)

    with client.stream("GET", "/research/stream", params={"topic": "x"}) as response:
        events = parse_sse(response.read().decode())

    assert [event for event, _ in events] == ["status", "error", "done"]
    assert events[1][1]["code"] == "internal"
    assert "gateway unreachable" not in events[1][1]["message"]


def test_stream_sends_the_code_of_a_user_facing_error(monkeypatch):
    def rejected_key(schema, prompt_name, **variables):
        raise UserFacingError("The AI gateway rejected the API key. Check GATEWAY_API_KEY.", "gateway_auth")

    monkeypatch.setattr(llm, "ask", rejected_key)

    with client.stream("GET", "/research/stream", params={"topic": "x"}) as response:
        events = parse_sse(response.read().decode())

    assert events[1] == (
        "error",
        {"code": "gateway_auth", "message": "The AI gateway rejected the API key. Check GATEWAY_API_KEY."},
    )


def test_stream_maps_a_rejected_gateway_key_instead_of_internal(monkeypatch):
    def fake_search_web(query, max_results):
        return [SearchHit(url=f"https://{query.replace(' ', '-')}.example.com", title=query, query=query)]

    def rejected(_chain, _prompt):
        request = httpx2.Request("POST", "http://gateway.test/openai/v1")
        response = httpx2.Response(401, request=request)
        raise openai.AuthenticationError("invalid api key sk-secret-token", response=response, body=None)

    monkeypatch.setattr(search, "search_web", fake_search_web)
    monkeypatch.setattr(llm, "call_gateway", rejected)

    with client.stream("GET", "/research/stream", params={"topic": "x"}) as response:
        body = response.read().decode()
        events = parse_sse(body)

    assert [event for event, _ in events] == ["status", "error", "done"]
    assert events[1][1]["code"] == "gateway_auth"
    assert "GATEWAY_API_KEY" in events[1][1]["message"]
    assert "sk-secret-token" not in body
    assert "internal" not in events[1][1]["code"]


def test_stream_maps_an_unknown_gateway_model(monkeypatch):
    def fake_search_web(query, max_results):
        return [SearchHit(url=f"https://{query.replace(' ', '-')}.example.com", title=query, query=query)]

    def missing_model(_chain, _prompt):
        request = httpx2.Request("POST", "http://gateway.test/openai/v1")
        response = httpx2.Response(404, request=request)
        raise openai.NotFoundError("no such model", response=response, body=None)

    monkeypatch.setattr(search, "search_web", fake_search_web)
    monkeypatch.setattr(llm, "call_gateway", missing_model)

    with client.stream("GET", "/research/stream", params={"topic": "x"}) as response:
        events = parse_sse(response.read().decode())

    assert events[1][1]["code"] == "gateway_model"
    assert "GATEWAY_MODEL" in events[1][1]["message"]


def test_stream_validates_parameters():
    assert client.get("/research/stream").status_code == 422
    assert client.get("/research/stream", params={"topic": ""}).status_code == 422
    assert client.get("/research/stream", params={"topic": "x", "max_links": 0}).status_code == 422


def test_healthz():
    assert client.get("/healthz").json() == {"status": "ok"}


def test_stream_writes_guide_for_learn_query(fake_agent, monkeypatch):
    monkeypatch.setattr(settings, "ostra_crawler_mcp_url", "http://ostra-crawler:8080/mcp")
    monkeypatch.setattr(settings, "max_sources", 2)
    page = Page(url="https://example.com", done=True, status="completed", markdown="# ok")
    monkeypatch.setattr(crawler, "fetch_page", lambda url: page)

    with client.stream(
        "GET",
        "/research/stream",
        params={"topic": "learn rust async", "max_links": 2},
    ) as response:
        events = parse_sse(response.read().decode())

    types = [event for event, _ in events]
    assert types.index("result") < types.index("answer")
    assert types.index("answer") < types.index("done")
    answer = next(data for event, data in events if event == "answer")
    assert answer["format"] == "guide"
    assert 3 <= len(answer["steps"]) <= 7
    cited = set(answer["overview"]["sources"])
    for step in answer["steps"]:
        cited.update(step["sources"])
    assert cited
    assert cited <= {1, 2}
    assert 99 not in cited


def test_stream_writes_summary_for_what_is_query(fake_agent, monkeypatch):
    monkeypatch.setattr(settings, "ostra_crawler_mcp_url", "http://ostra-crawler:8080/mcp")
    monkeypatch.setattr(settings, "max_sources", 2)
    page = Page(url="https://example.com", done=True, status="completed", markdown="# ok")
    monkeypatch.setattr(crawler, "fetch_page", lambda url: page)

    with client.stream(
        "GET",
        "/research/stream",
        params={"topic": "what is tokio", "max_links": 2},
    ) as response:
        events = parse_sse(response.read().decode())

    types = [event for event, _ in events]
    assert types.index("result") < types.index("answer")
    assert types.index("answer") < types.index("done")
    answer = next(data for event, data in events if event == "answer")
    assert answer["format"] == "summary"
    assert answer["steps"] == []
    assert 2 <= sentence_count(answer["overview"]["text"]) <= 4
    assert set(answer["overview"]["sources"]) <= {1, 2}
    assert 99 not in answer["overview"]["sources"]


def test_stream_keeps_links_when_write_answer_returns_no_answer(fake_agent, monkeypatch):
    monkeypatch.setattr(settings, "ostra_crawler_mcp_url", "http://ostra-crawler:8080/mcp")
    monkeypatch.setattr(settings, "max_sources", 2)
    page = Page(url="https://example.com", done=True, status="completed", markdown="# ok")
    monkeypatch.setattr(crawler, "fetch_page", lambda url: page)

    working_ask = llm.ask

    def ask_with_uncited_answer(schema, prompt_name, **variables):
        if schema is Answer:
            return Answer(
                format="summary",
                overview=Overview(text="No usable citations.", sources=[99]),
                steps=[],
                next_topics=[],
            )

        return working_ask(schema, prompt_name, **variables)

    monkeypatch.setattr(llm, "ask", ask_with_uncited_answer)

    with client.stream("GET", "/research/stream", params={"topic": "rust", "max_links": 2}) as response:
        events = parse_sse(response.read().decode())

    types = [event for event, _ in events]
    assert "result" in types
    assert "writing" in [data.get("stage") for event, data in events if event == "status"]
    assert "answer" not in types
    assert types[-1] == "done"
    result = next(data for event, data in events if event == "result")
    assert len(result["resources"]) == 2


def test_stream_keeps_links_when_all_fetched_pages_fail(fake_agent, monkeypatch):
    monkeypatch.setattr(settings, "ostra_crawler_mcp_url", "http://ostra-crawler:8080/mcp")
    monkeypatch.setattr(settings, "max_sources", 2)

    def fail_fetch(_url):
        raise RuntimeError("timeout")

    monkeypatch.setattr(crawler, "fetch_page", fail_fetch)

    with client.stream("GET", "/research/stream", params={"topic": "rust", "max_links": 2}) as response:
        events = parse_sse(response.read().decode())

    types = [event for event, _ in events]
    assert "result" in types
    assert "read" in types
    assert "answer" not in types
    assert "writing" not in [data.get("stage") for event, data in events if event == "status"]
    assert types[-1] == "done"
    result = next(data for event, data in events if event == "result")
    assert len(result["resources"]) == 2
    reads = [data for event, data in events if event == "read"]
    assert reads
    assert all(not data["ok"] for data in reads)
    assert all(data["markdown"] == "" for data in reads)
    assert all(data["error"] == "timeout" for data in reads)
    assert {data["index"] for data in reads} == {1, 2}
    for data in reads:
        assert result["resources"][data["index"] - 1]["url"] == data["url"]


def sentence_count(text: str) -> int:
    return len([part for part in text.replace("?", ".").replace("!", ".").split(".") if part.strip()])


def test_stream_adds_a_second_search_to_the_same_thread(fake_agent, monkeypatch):
    monkeypatch.setattr(settings, "ostra_crawler_mcp_url", None)
    first = parse_sse(client.get("/research/stream", params={"topic": "rust"}).text)
    thread_id = dict(first)["thread"]["id"]
    second = parse_sse(
        client.get("/research/stream", params={"topic": "rust async", "thread_id": thread_id}).text
    )

    assert dict(second)["thread"]["id"] == thread_id
    thread = client.get(f"/research/threads/{thread_id}").json()
    assert thread["title"] == "rust"
    assert [run["topic"] for run in thread["runs"]] == ["rust", "rust async"]
