import contextvars
import threading

import pytest

from ostra_agent.config import settings
from ostra_agent.crawler import Page
from ostra_agent.errors import UserFacingError
from ostra_agent.models import FetchedSource, NotesContent, RelatedTopics, Resource, SearchPlan, Selection
from ostra_agent.nodes import (
    dedupe,
    expand_topics,
    extract_notes,
    fetch_sources,
    format_candidates,
    normalize_url,
    notes_from_page,
    pages_to_fetch,
    plan,
    rank,
    read_ranked_page,
    short_list,
)
from ostra_agent.search import SearchHit

# Used by the extract_notes contextvars regression test. ThreadPoolExecutor workers do not
# inherit ContextVar values unless extract_notes copies the calling context into each worker.
_NOTE_WORKER_TOKEN: contextvars.ContextVar[object | None] = contextvars.ContextVar(
    "note_worker_token", default=None
)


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


def fetched(index, url="https://a.com", title="A", markdown="# body", error=""):
    return FetchedSource(index=index, url=url, title=title, markdown=markdown, error=error)


def test_extract_notes_skips_failed_and_empty_pages(fake_model):
    model = fake_model(
        NotesContent(summary="About A", key_points=["one"], steps=["do"], pitfalls=["careful"])
    )

    result = extract_notes(
        {
            "topic": "rust",
            "fetched_sources": [
                fetched(1, "https://a.com/ok", "OK", markdown="# good page"),
                fetched(2, "https://a.com/bad", "Bad", markdown="", error="crawl down"),
                fetched(3, "https://a.com/blank", "Blank", markdown="   "),
            ],
        }
    )["page_notes"]

    assert [notes.index for notes in result] == [1]
    assert result[0].summary == "About A"
    assert result[0].key_points == ["one"]
    assert result[0].steps == ["do"]
    assert result[0].pitfalls == ["careful"]
    assert model.schema is NotesContent
    assert model.prompt.startswith("extract-notes\ntopic: rust\n")
    assert "title: OK" in model.prompt
    assert "url: https://a.com/ok" in model.prompt
    assert "# good page" in model.prompt


def test_extract_notes_truncates_markdown_before_the_call(fake_model, monkeypatch):
    monkeypatch.setattr(settings, "max_page_chars", 10)
    model = fake_model(NotesContent(summary="s", key_points=[], steps=[], pitfalls=[]))

    extract_notes(
        {
            "topic": "x",
            "fetched_sources": [fetched(1, markdown="abcdefghijklmnop")],
        }
    )

    assert "markdown: abcdefghij" in model.prompt
    assert "abcdefghijklmnop" not in model.prompt


def test_extract_notes_drops_only_the_failed_page(monkeypatch):
    monkeypatch.setattr(settings, "max_parallel_fetches", 2)
    calls: list[str] = []

    def fake_ask(schema, prompt_name, **variables):
        calls.append(variables["url"])
        if variables["url"].endswith("/bad"):
            raise ValueError("Invalid json output")
        if variables["url"].endswith("/boom"):
            raise RuntimeError("unexpected worker failure")
        return NotesContent(
            summary=f"notes for {variables['title']}",
            key_points=["a"],
            steps=["step"],
            pitfalls=[],
        )

    monkeypatch.setattr("ostra_agent.nodes.ask", fake_ask)

    result = extract_notes(
        {
            "topic": "x",
            "fetched_sources": [
                fetched(3, "https://a.com/bad", "Bad", markdown="# bad"),
                fetched(1, "https://a.com/ok", "OK", markdown="# ok"),
                fetched(2, "https://a.com/boom", "Boom", markdown="# boom"),
            ],
        }
    )["page_notes"]

    assert sorted(calls) == ["https://a.com/bad", "https://a.com/boom", "https://a.com/ok"]
    assert [notes.index for notes in result] == [1]
    assert result[0].summary == "notes for OK"
    assert result[0].key_points == ["a"]
    assert result[0].steps == ["step"]
    assert result[0].pitfalls == []


def test_extract_notes_drops_a_page_when_gateway_fails(monkeypatch):
    monkeypatch.setattr(settings, "max_parallel_fetches", 2)

    def fake_ask(schema, prompt_name, **variables):
        if variables["url"].endswith("/down"):
            raise UserFacingError("AI gateway unavailable, try again in a few seconds", "gateway_paused")
        return NotesContent(summary="kept", key_points=["one"], steps=[], pitfalls=[])

    monkeypatch.setattr("ostra_agent.nodes.ask", fake_ask)

    result = extract_notes(
        {
            "topic": "x",
            "fetched_sources": [
                fetched(1, "https://a.com/ok", "OK", markdown="# ok"),
                fetched(2, "https://a.com/down", "Down", markdown="# down"),
            ],
        }
    )["page_notes"]

    assert [notes.index for notes in result] == [1]
    assert result[0].summary == "kept"


def test_extract_notes_raises_when_every_page_hits_a_gateway_error(monkeypatch):
    monkeypatch.setattr(settings, "max_parallel_fetches", 2)

    def fake_ask(schema, prompt_name, **variables):
        raise UserFacingError("Langfuse has no prompt 'extract-notes'", "langfuse_prompt_missing")

    monkeypatch.setattr("ostra_agent.nodes.ask", fake_ask)

    with pytest.raises(UserFacingError, match="extract-notes") as failure:
        extract_notes(
            {
                "topic": "x",
                "fetched_sources": [
                    fetched(1, "https://a.com/one", "One", markdown="# one"),
                    fetched(2, "https://a.com/two", "Two", markdown="# two"),
                ],
            }
        )

    assert failure.value.code == "langfuse_prompt_missing"


def test_extract_notes_returns_empty_when_every_page_is_skipped():
    assert extract_notes(
        {
            "topic": "x",
            "fetched_sources": [
                fetched(1, "https://a.com/bad", "Bad", markdown="", error="crawl down"),
                fetched(2, "https://a.com/blank", "Blank", markdown="   "),
            ],
        }
    ) == {"page_notes": []}


def test_extract_notes_raises_when_the_only_page_hits_a_gateway_error(monkeypatch):
    def fake_ask(schema, prompt_name, **variables):
        raise UserFacingError("AI gateway unavailable, try again in a few seconds", "gateway_paused")

    monkeypatch.setattr("ostra_agent.nodes.ask", fake_ask)

    with pytest.raises(UserFacingError, match="AI gateway unavailable") as failure:
        extract_notes(
            {
                "topic": "x",
                "fetched_sources": [fetched(1, "https://a.com/only", "Only", markdown="# only")],
            }
        )

    assert failure.value.code == "gateway_paused"


def test_extract_notes_raises_user_facing_error_among_mixed_failures(monkeypatch):
    monkeypatch.setattr(settings, "max_parallel_fetches", 2)

    def fake_ask(schema, prompt_name, **variables):
        if variables["url"].endswith("/bad"):
            raise ValueError("Invalid json output")
        raise UserFacingError("Langfuse rejected the API keys", "langfuse_auth")

    monkeypatch.setattr("ostra_agent.nodes.ask", fake_ask)

    with pytest.raises(UserFacingError, match="Langfuse rejected") as failure:
        extract_notes(
            {
                "topic": "x",
                "fetched_sources": [
                    fetched(1, "https://a.com/bad", "Bad", markdown="# bad"),
                    fetched(2, "https://a.com/auth", "Auth", markdown="# auth"),
                ],
            }
        )

    assert failure.value.code == "langfuse_auth"


def test_extract_notes_raises_user_facing_error_from_lowest_source_index(monkeypatch):
    monkeypatch.setattr(settings, "max_parallel_fetches", 2)

    def fake_ask(schema, prompt_name, **variables):
        if variables["url"].endswith("/high"):
            raise UserFacingError("AI gateway unavailable, try again in a few seconds", "gateway_paused")
        raise UserFacingError("Langfuse has no prompt 'extract-notes'", "langfuse_prompt_missing")

    monkeypatch.setattr("ostra_agent.nodes.ask", fake_ask)

    with pytest.raises(UserFacingError, match="extract-notes") as failure:
        extract_notes(
            {
                "topic": "x",
                "fetched_sources": [
                    fetched(3, "https://a.com/high", "High", markdown="# high"),
                    fetched(1, "https://a.com/low", "Low", markdown="# low"),
                ],
            }
        )

    assert failure.value.code == "langfuse_prompt_missing"


def test_extract_notes_trims_lists_longer_than_five(fake_model):
    fake_model(
        NotesContent(
            summary="long lists",
            key_points=["a", "b", "c", "d", "e", "f"],
            steps=["1", "2", "3", "4", "5", "6"],
            pitfalls=["p1", "p2", "p3", "p4", "p5", "p6"],
        )
    )

    result = extract_notes(
        {
            "topic": "x",
            "fetched_sources": [fetched(1, markdown="# page")],
        }
    )["page_notes"]

    assert len(result) == 1
    assert result[0].key_points == ["a", "b", "c", "d", "e"]
    assert result[0].steps == ["1", "2", "3", "4", "5"]
    assert result[0].pitfalls == ["p1", "p2", "p3", "p4", "p5"]


def test_short_list_removes_blank_items():
    assert short_list([" ", "step", "", "  keep  ", "\t"]) == ["step", "keep"]


def test_extract_notes_sorts_successful_notes_by_source_index(monkeypatch):
    monkeypatch.setattr(settings, "max_parallel_fetches", 2)
    started: list[str] = []
    release_slow = threading.Event()

    def fake_ask(schema, prompt_name, **variables):
        started.append(variables["url"])
        if variables["url"].endswith("/slow"):
            assert release_slow.wait(timeout=2)
        else:
            release_slow.set()
        return NotesContent(summary=variables["title"], key_points=[], steps=[], pitfalls=[])

    monkeypatch.setattr("ostra_agent.nodes.ask", fake_ask)

    result = extract_notes(
        {
            "topic": "x",
            "fetched_sources": [
                fetched(2, "https://a.com/fast", "Fast", markdown="# fast"),
                fetched(1, "https://a.com/slow", "Slow", markdown="# slow"),
            ],
        }
    )["page_notes"]

    assert [notes.index for notes in result] == [1, 2]
    assert [notes.summary for notes in result] == ["Slow", "Fast"]
    assert set(started) == {"https://a.com/fast", "https://a.com/slow"}


def test_extract_notes_passes_contextvars_to_worker_threads(monkeypatch):
    monkeypatch.setattr(settings, "max_parallel_fetches", 2)
    expected = object()
    seen: list[object] = []

    def fake_ask(schema, prompt_name, **variables):
        seen.append(_NOTE_WORKER_TOKEN.get())
        return NotesContent(summary=variables["title"], key_points=[], steps=[], pitfalls=[])

    monkeypatch.setattr("ostra_agent.nodes.ask", fake_ask)
    token = _NOTE_WORKER_TOKEN.set(expected)
    try:
        result = extract_notes(
            {
                "topic": "rust",
                "fetched_sources": [
                    fetched(1, "https://a.com/one", "One"),
                    fetched(2, "https://a.com/two", "Two"),
                ],
            }
        )["page_notes"]
    finally:
        _NOTE_WORKER_TOKEN.reset(token)

    assert [notes.index for notes in result] == [1, 2]
    assert seen == [expected, expected]


def test_notes_from_page_keeps_the_source_index(fake_model):
    fake_model(NotesContent(summary="S", key_points=[], steps=[], pitfalls=[]))

    notes = notes_from_page("topic", fetched(4, title="T", markdown="# m"))

    assert notes is not None
    assert notes.index == 4
    assert notes.summary == "S"
