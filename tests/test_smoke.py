"""Offline smoke tests for the combined agent: API, CLI, memory, search fallback, and crawler."""

import asyncio
import json
import os
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import httpx2
import openai
import pytest
import uvicorn
from fastapi.testclient import TestClient
from mcp.server.fastmcp import FastMCP
from pydantic import HttpUrl, SecretStr

from ostra_agent import crawler, graph, llm, nodes, search, tracing
from ostra_agent.api import app
from ostra_agent.cli import main
from ostra_agent.config import settings
from ostra_agent.memory import open_memory, research_namespace
from ostra_agent.models import (
    Answer,
    NotesContent,
    Overview,
    Pick,
    RelatedTopics,
    Resource,
    SearchPlan,
    Selection,
)
from ostra_agent.search import SearchHit

client = TestClient(app)


def parse_sse(body: str) -> list[tuple[str, dict[str, Any]]]:
    events = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((lines["event"], json.loads(lines["data"])))
    return events


def install_fake_research(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_search_web(query: str, max_results: int) -> list[SearchHit]:
        return [SearchHit(url=f"https://{query.replace(' ', '-')}.example.com", title=query, query=query)]

    def fake_ask(schema: type, prompt_name: str, **variables: object) -> object:
        if schema is RelatedTopics:
            return RelatedTopics(topics=["tokio"])
        if schema is SearchPlan:
            return SearchPlan(queries=["a tutorial", "b docs"])
        if schema is NotesContent:
            return NotesContent(summary="short notes", key_points=["a"], steps=[], pitfalls=[])
        if schema is Answer:
            return Answer(
                format="summary",
                overview=Overview(text="summary", sources=[1]),
                steps=[],
                next_topics=[],
            )
        return Selection(picks=[Pick(index=i, kind="article", reason="good") for i in range(4)])

    monkeypatch.setattr(nodes, "ask", fake_ask)
    monkeypatch.setattr(nodes, "search_web", fake_search_web)
    monkeypatch.setattr(tracing, "flush", lambda: None)


@pytest.fixture
def mcp_crawler(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    mcp = FastMCP("ostra-crawler-stub", stateless_http=True, json_response=True)

    @mcp.tool()
    def fetch_page(url: str) -> str:
        if "gone" in url:
            return json.dumps(
                {"url": url, "status": "failed", "done": True, "error": "Not found.", "markdown": ""}
            )
        if "bad-json" in url:
            return "not-json"
        return json.dumps(
            {"url": url, "status": "completed", "done": True, "markdown": "# Example", "error": ""}
        )

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    config = uvicorn.Config(mcp.streamable_http_app(), host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    if not server.started:
        raise RuntimeError("crawler stub did not start")

    url = f"http://127.0.0.1:{port}/mcp"
    monkeypatch.setattr(settings, "ostra_crawler_mcp_url", HttpUrl(url))
    monkeypatch.setattr(settings, "ostra_crawler_api_key", SecretStr("stub-crawler-key"))
    try:
        yield url
    finally:
        server.should_exit = True
        thread.join(timeout=5)


def test_healthz() -> None:
    assert client.get("/healthz").json() == {"status": "ok"}


def test_research_stream_runs_the_full_graph_and_saves_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    install_fake_research(monkeypatch)
    monkeypatch.setattr(settings, "user_id", "smoke-user")

    with client.stream("GET", "/research/stream", params={"topic": "rust smoke", "max_links": 2}) as response:
        assert response.status_code == 200
        events = parse_sse(response.read().decode())

    types = [event for event, _ in events]
    assert types[0] == "status"
    assert "topics" in types
    assert "plan" in types
    assert types.count("search") == 4
    assert "result" in types
    assert types[-1] == "done"
    resources = next(data["resources"] for event, data in events if event == "result")
    assert len(resources) == 2

    store = graph.research_graph.store
    assert store is not None
    memories = store.search(research_namespace("smoke-user"))
    saved = [memory.value for memory in memories if memory.value["topic"] == "rust smoke"]
    assert len(saved) == 1
    assert saved[0]["related_topics"] == ["tokio"]
    assert [item["url"] for item in saved[0]["resources"]] == [item["url"] for item in resources]


@pytest.mark.parametrize("status", [401, 403])
def test_stream_maps_gateway_auth_failures(monkeypatch: pytest.MonkeyPatch, status: int) -> None:
    def fake_search_web(query: str, max_results: int) -> list[SearchHit]:
        return [SearchHit(url="https://example.com", title=query, query=query)]

    def rejected(_chain: object, _prompt: object) -> object:
        request = httpx2.Request("POST", "http://gateway.test/openai/v1")
        response = httpx2.Response(status, request=request)
        raise openai.AuthenticationError("invalid api key sk-secret-token", response=response, body=None)

    monkeypatch.setattr(nodes, "search_web", fake_search_web)
    monkeypatch.setattr(llm, "call_gateway", rejected)

    with client.stream("GET", "/research/stream", params={"topic": "auth"}) as response:
        body = response.read().decode()
        events = parse_sse(body)

    assert events[1][1]["code"] == "gateway_auth"
    assert "GATEWAY_API_KEY" in events[1][1]["message"]
    assert "sk-secret-token" not in body


def test_stream_maps_unknown_gateway_model(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_search_web(query: str, max_results: int) -> list[SearchHit]:
        return [SearchHit(url="https://example.com", title=query, query=query)]

    def missing_model(_chain: object, _prompt: object) -> object:
        request = httpx2.Request("POST", "http://gateway.test/openai/v1")
        response = httpx2.Response(404, request=request)
        raise openai.NotFoundError("no such model", response=response, body=None)

    monkeypatch.setattr(nodes, "search_web", fake_search_web)
    monkeypatch.setattr(llm, "call_gateway", missing_model)

    with client.stream("GET", "/research/stream", params={"topic": "model"}) as response:
        events = parse_sse(response.read().decode())

    assert events[1][1]["code"] == "gateway_model"
    assert "GATEWAY_MODEL" in events[1][1]["message"]


def test_stream_hides_unexpected_error_details(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken_model(schema: type, prompt_name: str, **variables: object) -> object:
        raise RuntimeError("secret internal boom leaked-path")

    monkeypatch.setattr(nodes, "ask", broken_model)

    with client.stream("GET", "/research/stream", params={"topic": "boom"}) as response:
        body = response.read().decode()
        events = parse_sse(body)

    assert [event for event, _ in events] == ["status", "error", "done"]
    assert events[1][1]["code"] == "internal"
    assert "secret internal boom" not in body
    assert "leaked-path" not in body


def test_cli_prints_json_from_a_stubbed_run(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    install_fake_research(monkeypatch)
    monkeypatch.setattr(sys, "argv", ["ostra-agent", "cli smoke", "--json"])

    assert main() == 0
    payload = json.loads(capsys.readouterr().out)
    assert "resources" in payload
    assert payload["resources"]
    assert payload["resources"][0]["url"].startswith("https://")
    assert "answer" in payload


def test_cli_startup_fails_outside_local_even_with_user_id(tmp_path: Path) -> None:
    env = os.environ.copy()
    env.update(
        {
            "GATEWAY_BASE_URL": "http://gateway.test/openai/v1",
            "GATEWAY_API_KEY": "test-gateway-key",
            "LANGFUSE_BASE_URL": "http://langfuse.test",
            "LANGFUSE_PUBLIC_KEY": "pk-lf-test",
            "LANGFUSE_SECRET_KEY": "sk-lf-test",
            "ENVIRONMENT": "production",
            "USER_ID": "alice",
        }
    )
    result = subprocess.run(
        [sys.executable, "-m", "ostra_agent.cli", "rust"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    combined = result.stdout + result.stderr
    assert "Configure authentication for environment 'production'" in combined
    assert "Traceback" not in combined


def test_search_falls_back_from_searxng_to_duckduckgo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "search_providers", ["searxng", "duckduckgo"])
    monkeypatch.setattr(settings, "searxng_url", HttpUrl("http://searxng.test"))
    monkeypatch.setattr(search, "DUCKDUCKGO_RETRY_DELAY_SECONDS", 0)

    def fail_searxng(
        url: str, params: object = None, headers: object = None, timeout: object = None
    ) -> object:
        raise httpx.ConnectError("searxng down")

    class FakeDDGS:
        def __init__(self, timeout: object = None) -> None:
            pass

        def text(self, query: str, max_results: int) -> list[dict[str, str]]:
            return [{"href": "https://fallback.example/docs", "title": "Fallback", "body": "ddg"}]

    monkeypatch.setattr(httpx, "get", fail_searxng)
    monkeypatch.setattr(search, "DDGS", FakeDDGS)

    hits = search.search_web("rust async", 5)
    assert [hit.url for hit in hits] == ["https://fallback.example/docs"]
    assert hits[0].query == "rust async"


def test_fetch_page_against_local_mcp_stub(mcp_crawler: str) -> None:
    page = crawler.fetch_page("https://example.com/")
    assert page.done is True
    assert page.status == "completed"
    assert page.markdown == "# Example"

    failed = crawler.fetch_page("https://example.com/gone")
    assert failed.status == "failed"
    assert failed.error == "Not found."
    assert failed.markdown == ""

    with pytest.raises(RuntimeError, match="not JSON"):
        crawler.fetch_page("https://example.com/bad-json")

    with pytest.raises(LookupError, match="no tool named"):
        asyncio.run(crawler.call_tool("missing_tool", {}))


def test_fetch_page_works_inside_a_running_event_loop(mcp_crawler: str) -> None:
    async def read() -> crawler.Page:
        return crawler.fetch_page("https://example.com/")

    page = asyncio.run(read())
    assert page.markdown == "# Example"


def test_in_memory_store_keeps_runs_apart_by_user(monkeypatch: pytest.MonkeyPatch) -> None:
    checkpointer, store = open_memory()
    compiled = graph.build_research_agent(checkpointer, store)
    install_fake_research(monkeypatch)
    monkeypatch.setattr(settings, "user_id", "memory-a")
    compiled.invoke({"topic": "memory smoke", "max_links": 1}, config=graph.new_run_config())

    saved = store.search(research_namespace("memory-a"))
    assert any(item.value["topic"] == "memory smoke" for item in saved)
    assert store.search(research_namespace("memory-b")) == []


def test_postgres_open_failure_hides_the_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        settings,
        "database_url",
        SecretStr("postgresql://ostra:super-secret-password@127.0.0.1:1/ostra"),
    )

    class BoomPool:
        def __init__(self, *args: object, **kwargs: object) -> None:
            pass

        def open(self, wait: bool = True, timeout: float = 10) -> None:
            raise TimeoutError("pool initialization incomplete after 10 sec")

        def close(self) -> None:
            return None

    monkeypatch.setattr("ostra_agent.memory.ConnectionPool", BoomPool)

    with pytest.raises(Exception, match="Could not reach Postgres at DATABASE_URL") as caught:
        open_memory()
    assert "super-secret-password" not in str(caught.value)


def test_remember_falls_back_when_run_config_has_no_user(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "user_id", "fallback-user")
    store = graph.research_graph.store
    assert store is not None
    nodes.remember(
        {
            "topic": "fallback topic",
            "max_links": 1,
            "related_topics": [],
            "queries": [],
            "hits": [],
            "searched": [],
            "resources": [Resource(url="https://example.com", title="Ex", kind="article", reason="r")],
        },
        {},
        store=store,
    )
    saved = store.search(research_namespace("fallback-user"))
    assert any(item.value["topic"] == "fallback topic" for item in saved)
