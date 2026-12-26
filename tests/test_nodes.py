import contextvars
import threading
from typing import Any

import pytest

from ostra_agent.config import settings
from ostra_agent.crawler import Page
from ostra_agent.errors import UserFacingError
from ostra_agent.models import (
    Answer,
    CodeBlock,
    FetchedSource,
    GuideStep,
    NotesContent,
    Overview,
    PageNotes,
    RelatedTopics,
    Resource,
    SearchPlan,
    Selection,
)
from ostra_agent.nodes.answering import write_answer
from ostra_agent.nodes.code_blocks import find_code_blocks
from ostra_agent.nodes.planning import expand_topics, plan
from ostra_agent.nodes.reading import (
    _notes_from_page,
    _read_page,
    extract_notes,
    fetch_sources,
    pages_to_fetch,
)
from ostra_agent.nodes.searching import _format_candidates, _page_key, _remove_duplicates, rank
from ostra_agent.nodes.texts import clean_texts
from ostra_agent.search import SearchHit

_NOTE_WORKER_TOKEN: contextvars.ContextVar[object | None] = contextvars.ContextVar(
    "note_worker_token", default=None
)


def hit(url, title="t"):
    return SearchHit(url=url, title=title, snippet="s")


def resource(url, title="t", kind="article"):
    return Resource(url=url, title=title, kind=kind, reason="good")


def prompt_user_text(model) -> str:
    """Returns the compiled user message text from a FakeModel chat call."""
    assert isinstance(model.prompt, list)
    assert model.prompt[0]["role"] == "system"
    assert model.prompt[1]["role"] == "user"
    content = model.prompt[1]["content"]
    assert isinstance(content, str)
    return content


def test_expand_topics_asks_for_related_topics(fake_model, monkeypatch):
    monkeypatch.setattr(settings, "num_related_topics", 2)
    model = fake_model(RelatedTopics(topics=["Kubernetes", "cgroups"]))

    assert expand_topics({"topic": "Docker"}) == {"related_topics": ["Kubernetes", "cgroups"]}
    assert model.schema is RelatedTopics
    assert prompt_user_text(model) == "related-topics\ntopic: Docker\nk: 2"


def test_plan_asks_for_a_search_plan(fake_model):
    model = fake_model(SearchPlan(queries=["a", "b"]))

    assert plan({"topic": "rust"})["queries"] == ["rust", "a", "b"]
    assert model.schema is SearchPlan
    assert prompt_user_text(model).startswith("plan-queries\ntopic: rust\n")


def test_rank_puts_candidates_in_the_prompt(fake_model):
    model = fake_model(Selection(picks=[]))

    hits = [SearchHit(url="https://x.dev", title="X docs", snippet="about x")]
    rank({"topic": "x", "max_links": 5, "hits": hits})

    assert model.schema is Selection
    user = prompt_user_text(model)
    assert user.startswith("rank-results\ntopic: x\n")
    assert "0. X docs | https://x.dev | about x" in user
    assert user.endswith("k: 5")


def test_format_candidates_truncates_snippets():
    out = _format_candidates([SearchHit(url="u", title="t", snippet="y" * 500)])
    assert out.count("y") == 200


def test_normalize_url_ignores_scheme_www_slash_and_fragment():
    assert _page_key("https://www.Example.com/docs/#intro") == _page_key("http://example.com/docs")


def test_dedupe_keeps_first_occurrence():
    hits = [hit("https://a.com/x", "first"), hit("http://www.a.com/x/", "second"), hit("https://b.com")]
    assert [h.title for h in _remove_duplicates(hits)] == ["first", "t"]


def test_pages_to_fetch_skips_videos_and_keeps_ranked_indexes(monkeypatch):
    monkeypatch.setattr(settings, "ostra_crawler_mcp_url", "http://ostra-crawler:8080/mcp")
    monkeypatch.setattr(settings, "max_sources", 2)
    resources = [
        resource("https://a.com", "A", "article"),
        resource("https://b.com", "B", "video"),
        resource("https://c.com", "C", "tutorial"),
        resource("https://d.com", "D", "documentation"),
    ]

    assert [(index, item.url) for index, item in pages_to_fetch(resources)] == [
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
    monkeypatch.setattr(settings, "max_page_chars", 10)
    full_markdown = "abcdefghijklmnop"
    assert len(full_markdown) > settings.max_page_chars
    calls: list[str] = []
    streamed: list[dict[str, Any]] = []

    def fake_fetch_page(url):
        calls.append(url)
        if url.endswith("/bad"):
            raise RuntimeError("crawl down")
        if url.endswith("/slow"):
            return Page(url=url, done=False)

        return Page(url=url, done=True, status="completed", markdown=full_markdown)

    monkeypatch.setattr("ostra_agent.crawler.fetch_page", fake_fetch_page)
    monkeypatch.setattr("ostra_agent.nodes.reading._progress_writer", lambda: streamed.append)

    resources = [
        resource("https://a.com/ok", "OK"),
        resource("https://a.com/video", "Video", "video"),
        resource("https://a.com/bad", "Bad"),
        resource("https://a.com/slow", "Slow"),
    ]
    result = fetch_sources({"resources": resources})["fetched_sources"]

    assert [source.index for source in result] == [1, 3, 4]
    assert result[0].markdown == full_markdown
    assert result[0].error == ""
    assert result[1].error == "crawl down"
    assert result[1].markdown == ""
    assert result[2].error == "Page was not ready in time"
    assert calls.count("https://a.com/slow") == 2

    assert len(streamed) == 3
    assert all(event["event"] == "read" for event in streamed)
    assert {event["total"] for event in streamed} == {3}
    assert sorted(event["done"] for event in streamed) == [1, 2, 3]
    by_index = {event["index"]: event for event in streamed}
    assert by_index[1]["ok"] is True
    assert by_index[1]["markdown"] == full_markdown
    assert len(by_index[1]["markdown"]) > settings.max_page_chars
    assert by_index[1]["error"] == ""
    assert by_index[1]["url"] == "https://a.com/ok"
    assert by_index[3]["ok"] is False
    assert by_index[3]["markdown"] == ""
    assert by_index[3]["error"] == "crawl down"
    assert by_index[4]["ok"] is False
    assert by_index[4]["markdown"] == ""
    assert by_index[4]["error"] == "Page was not ready in time"


def test_read_ranked_page_retries_once_then_keeps_a_failed_status(monkeypatch):
    pages = iter(
        [
            Page(url="https://a.com", done=False),
            Page(url="https://a.com", done=True, status="failed", error="Not found."),
        ]
    )
    monkeypatch.setattr("ostra_agent.crawler.fetch_page", lambda url: next(pages))

    source = _read_page(2, resource("https://a.com", "A"))

    assert source.index == 2
    assert source.error == "Not found."
    assert source.markdown == ""


def test_read_ranked_page_uses_fallback_when_exception_message_is_empty(monkeypatch):
    def fake_fetch_page(url):
        raise TimeoutError()

    monkeypatch.setattr("ostra_agent.crawler.fetch_page", fake_fetch_page)

    source = _read_page(1, resource("https://a.com", "A"))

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
    user = prompt_user_text(model)
    assert user.startswith("extract-notes\ntopic: rust\n")
    assert "title: OK" in user
    assert "url: https://a.com/ok" in user
    assert "# good page" in user


def test_extract_notes_truncates_markdown_before_the_call(fake_model, monkeypatch):
    monkeypatch.setattr(settings, "max_page_chars", 10)
    model = fake_model(NotesContent(summary="s", key_points=[], steps=[], pitfalls=[]))

    extract_notes(
        {
            "topic": "x",
            "fetched_sources": [fetched(1, markdown="abcdefghijklmnop")],
        }
    )

    user = prompt_user_text(model)
    assert "markdown: abcdefghij" in user
    assert "abcdefghijklmnop" not in user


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

    monkeypatch.setattr("ostra_agent.llm.ask", fake_ask)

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

    monkeypatch.setattr("ostra_agent.llm.ask", fake_ask)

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

    monkeypatch.setattr("ostra_agent.llm.ask", fake_ask)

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

    monkeypatch.setattr("ostra_agent.llm.ask", fake_ask)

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

    monkeypatch.setattr("ostra_agent.llm.ask", fake_ask)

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

    monkeypatch.setattr("ostra_agent.llm.ask", fake_ask)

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
    assert clean_texts([" ", "step", "", "  keep  ", "\t"]) == ["step", "keep"]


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

    monkeypatch.setattr("ostra_agent.llm.ask", fake_ask)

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

    monkeypatch.setattr("ostra_agent.llm.ask", fake_ask)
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

    notes = _notes_from_page("topic", fetched(4, title="T", markdown="# m"))

    assert notes.index == 4
    assert notes.summary == "S"


def page_notes(index, summary="s"):
    return PageNotes(index=index, summary=summary, key_points=["p"], steps=[], pitfalls=[])


def test_write_answer_skips_when_there_are_no_notes(fake_model):
    model = fake_model(
        Answer(
            format="summary",
            overview=Overview(text="should not run", sources=[]),
            steps=[],
            next_topics=[],
        )
    )

    assert write_answer({"topic": "x", "page_notes": [], "related_topics": ["y"]}) == {"answer": None}
    assert model.prompt is None


def test_write_answer_guide_for_learn_query(fake_model):
    model = fake_model(
        Answer(
            format="guide",
            overview=Overview(text="Learn Rust async step by step.", sources=[1, 99]),
            steps=[
                GuideStep(
                    title="Futures",
                    explanation="Start with Future.",
                    try_this="Read a Future trait page.",
                    sources=[1],
                ),
                GuideStep(
                    title="async/await",
                    explanation="Write async fn.",
                    try_this="",
                    sources=[1, 3],
                ),
                GuideStep(
                    title="Runtime",
                    explanation="Run with Tokio.",
                    try_this="Cargo add tokio.",
                    sources=[3, 3, 7],
                ),
            ],
            next_topics=[],
        )
    )

    result = write_answer(
        {
            "topic": "learn rust async",
            "page_notes": [page_notes(1, "futures"), page_notes(3, "tokio")],
            "related_topics": ["Tokio runtime", "Pin in Rust"],
        }
    )["answer"]

    assert result is not None
    assert result.format == "guide"
    assert result.overview.sources == [1]
    assert [step.title for step in result.steps] == ["Futures", "async/await", "Runtime"]
    assert result.steps[2].sources == [3]
    assert result.next_topics == ["Tokio runtime", "Pin in Rust"]
    assert model.schema is Answer
    user = prompt_user_text(model)
    assert user.startswith("write-answer\ntopic: learn rust async\n")
    assert "[1] summary: futures" in user
    assert "[3] summary: tokio" in user


def test_write_answer_summary_for_what_is_query(fake_model):
    fake_model(
        Answer(
            format="summary",
            overview=Overview(
                text="Tokio is an async runtime for Rust. It schedules futures. "
                "Many servers use it in production.",
                sources=[2, 8],
            ),
            steps=[
                GuideStep(title="ignored", explanation="should drop", try_this="", sources=[2]),
            ],
            next_topics=["async Rust"],
        )
    )

    result = write_answer(
        {
            "topic": "what is tokio",
            "page_notes": [page_notes(2, "tokio overview")],
            "related_topics": ["futures"],
        }
    )["answer"]

    assert result is not None
    assert result.format == "summary"
    assert result.steps == []
    assert result.overview.sources == [2]
    assert result.next_topics == ["async Rust"]
    sentences = [
        part for part in result.overview.text.replace("?", ".").replace("!", ".").split(".") if part.strip()
    ]
    assert 2 <= len(sentences) <= 4


def test_write_answer_skips_when_the_model_answer_is_bad(monkeypatch):
    def broken_ask(schema, prompt_name, **variables):
        raise ValueError("Invalid json output")

    monkeypatch.setattr("ostra_agent.llm.ask", broken_ask)

    result = write_answer(
        {
            "topic": "x",
            "page_notes": [page_notes(1)],
            "related_topics": [],
        }
    )

    assert result == {"answer": None}


def test_write_answer_skips_when_the_gateway_fails(monkeypatch):
    def paused_ask(schema, prompt_name, **variables):
        raise UserFacingError("AI gateway unavailable, try again in a few seconds", "gateway_paused")

    monkeypatch.setattr("ostra_agent.llm.ask", paused_ask)

    result = write_answer(
        {
            "topic": "learn rust async",
            "page_notes": [page_notes(1)],
            "related_topics": ["tokio"],
        }
    )

    assert result == {"answer": None}


def test_write_answer_caps_guide_steps_and_keeps_only_real_sources(fake_model):
    steps = [
        GuideStep(title=f"Step {number}", explanation=f"Do {number}.", try_this="", sources=[1, 50])
        for number in range(1, 9)
    ]
    fake_model(
        Answer(
            format="guide",
            overview=Overview(text="A guide.", sources=[1, 50]),
            steps=steps,
            next_topics=["next"],
        )
    )

    result = write_answer(
        {
            "topic": "how to learn rust async",
            "page_notes": [page_notes(1)],
            "related_topics": ["other"],
        }
    )["answer"]

    assert result is not None
    assert result.format == "guide"
    assert len(result.steps) == 7
    assert result.overview.sources == [1]
    assert all(step.sources == [1] for step in result.steps)
    assert result.next_topics == ["next"]


def test_write_answer_returns_no_answer_when_a_summary_has_no_valid_citations(fake_model):
    fake_model(
        Answer(
            format="summary",
            overview=Overview(text="Intro with bad citations.", sources=[99]),
            steps=[],
            next_topics=["next"],
        )
    )

    result = write_answer(
        {
            "topic": "what is tokio",
            "page_notes": [page_notes(1), page_notes(3)],
            "related_topics": ["async"],
        }
    )

    assert result == {"answer": None}


def test_write_answer_drops_steps_without_valid_citations(fake_model):
    fake_model(
        Answer(
            format="guide",
            overview=Overview(text="Intro.", sources=[1]),
            steps=[
                GuideStep(title="One", explanation="First.", try_this="", sources=[1]),
                GuideStep(title="Two", explanation="Second.", try_this="", sources=[88]),
                GuideStep(title="Three", explanation="Third.", try_this="", sources=[]),
                GuideStep(title="Four", explanation="Fourth.", try_this="", sources=[3]),
                GuideStep(title="Five", explanation="Fifth.", try_this="", sources=[1, 99]),
            ],
            next_topics=[],
        )
    )

    result = write_answer(
        {
            "topic": "learn rust async",
            "page_notes": [page_notes(1), page_notes(3)],
            "related_topics": ["tokio"],
        }
    )["answer"]

    assert result is not None
    assert result.format == "guide"
    assert result.overview.sources == [1]
    assert [step.title for step in result.steps] == ["One", "Four", "Five"]
    assert result.steps[0].sources == [1]
    assert result.steps[1].sources == [3]
    assert result.steps[2].sources == [1]
    assert result.next_topics == ["tokio"]


def test_write_answer_returns_no_answer_when_too_few_cited_steps_remain_and_overview_is_uncited(
    fake_model,
):
    fake_model(
        Answer(
            format="guide",
            overview=Overview(text="Most steps lack real citations.", sources=[99]),
            steps=[
                GuideStep(title="One", explanation="First.", try_this="", sources=[1]),
                GuideStep(title="Two", explanation="Second.", try_this="", sources=[88]),
                GuideStep(title="Three", explanation="Third.", try_this="", sources=[]),
            ],
            next_topics=[],
        )
    )

    result = write_answer(
        {
            "topic": "learn rust async",
            "page_notes": [page_notes(1), page_notes(3)],
            "related_topics": ["tokio"],
        }
    )

    assert result == {"answer": None}


def test_write_answer_returns_no_answer_when_summary_overview_text_is_blank(fake_model):
    fake_model(
        Answer(
            format="summary",
            overview=Overview(text="   ", sources=[1]),
            steps=[],
            next_topics=["next"],
        )
    )

    result = write_answer(
        {
            "topic": "what is tokio",
            "page_notes": [page_notes(1)],
            "related_topics": ["async"],
        }
    )

    assert result == {"answer": None}


def test_write_answer_returns_no_answer_when_guide_overview_text_is_blank(fake_model):
    fake_model(
        Answer(
            format="guide",
            overview=Overview(text="", sources=[1]),
            steps=[
                GuideStep(title="One", explanation="First.", try_this="", sources=[1]),
                GuideStep(title="Two", explanation="Second.", try_this="", sources=[1]),
                GuideStep(title="Three", explanation="Third.", try_this="", sources=[1]),
            ],
            next_topics=[],
        )
    )

    result = write_answer(
        {
            "topic": "learn rust async",
            "page_notes": [page_notes(1)],
            "related_topics": ["tokio"],
        }
    )

    assert result == {"answer": None}


def test_write_answer_returns_no_answer_when_guide_overview_has_no_valid_citation(
    fake_model,
):
    fake_model(
        Answer(
            format="guide",
            overview=Overview(text="Intro with no real citation.", sources=[99]),
            steps=[
                GuideStep(title="One", explanation="First.", try_this="", sources=[1]),
                GuideStep(title="Two", explanation="Second.", try_this="", sources=[3]),
                GuideStep(title="Three", explanation="Third.", try_this="", sources=[1]),
            ],
            next_topics=["next"],
        )
    )

    result = write_answer(
        {
            "topic": "learn rust async",
            "page_notes": [page_notes(1), page_notes(3)],
            "related_topics": ["tokio"],
        }
    )

    assert result == {"answer": None}


def test_write_answer_returns_no_answer_when_a_guide_has_too_few_cited_steps(fake_model):
    fake_model(
        Answer(
            format="guide",
            overview=Overview(text="Too few steps for a guide.", sources=[1]),
            steps=[GuideStep(title="Only", explanation="One step.", try_this="", sources=[1])],
            next_topics=[],
        )
    )

    result = write_answer(
        {
            "topic": "learn rust async",
            "page_notes": [page_notes(1)],
            "related_topics": ["tokio"],
        }
    )

    assert result == {"answer": None}


def test_write_answer_filters_uncited_steps_before_the_seven_step_cap(fake_model):
    steps = [
        GuideStep(title="Bad one", explanation="Drop.", try_this="", sources=[99]),
        GuideStep(title="Bad two", explanation="Drop.", try_this="", sources=[]),
        GuideStep(title="Bad three", explanation="Drop.", try_this="", sources=[88]),
        GuideStep(title="Bad four", explanation="Drop.", try_this="", sources=[50]),
        GuideStep(title="Bad five", explanation="Drop.", try_this="", sources=[77]),
        GuideStep(title="Keep one", explanation="First good.", try_this="", sources=[1]),
        GuideStep(title="Keep two", explanation="Second good.", try_this="", sources=[3]),
        GuideStep(title="Keep three", explanation="Third good.", try_this="", sources=[1]),
        GuideStep(title="Keep four", explanation="Fourth good.", try_this="", sources=[3]),
    ]
    fake_model(
        Answer(
            format="guide",
            overview=Overview(text="A guide with late valid steps.", sources=[1]),
            steps=steps,
            next_topics=["next"],
        )
    )

    result = write_answer(
        {
            "topic": "learn rust async",
            "page_notes": [page_notes(1), page_notes(3)],
            "related_topics": ["tokio"],
        }
    )["answer"]

    assert result is not None
    assert result.format == "guide"
    assert [step.title for step in result.steps] == [
        "Keep one",
        "Keep two",
        "Keep three",
        "Keep four",
    ]
    assert all(step.sources for step in result.steps)


def test_find_code_blocks_reads_fences_and_inline_commands():
    markdown = (
        "Run `uv sync --locked` and see `main`.\n\n"
        "```python title=app.py\nif x:\n    run()\n```\n\n"
        "1. Install:\n\n   ```bash\n   npm ci\n   ```\n\n"
        "```\nnpm ci\n```\n\n```\n```\n\n"
        f"```\n{'x' * 1001}\n```\n"
    )

    assert find_code_blocks(markdown) == [
        CodeBlock(language="", text="uv sync --locked"),
        CodeBlock(language="python", text="if x:\n    run()"),
        CodeBlock(language="bash", text="npm ci"),
    ]


def test_extract_notes_keeps_the_exact_code_that_the_model_selects(fake_model):
    model = fake_model(
        NotesContent(summary="s", key_points=[], steps=[], pitfalls=[], code_numbers=[2, 2, 9, 0])
    )
    markdown = "```bash\nnpm ci\n```\n\n```bash\nnpm test\n```"

    notes = extract_notes({"topic": "x", "fetched_sources": [fetched(1, markdown=markdown)]})["page_notes"]

    assert notes[0].code == [CodeBlock(language="bash", text="npm test")]
    assert "code: code 1:\nnpm ci\n\ncode 2:\nnpm test" in prompt_user_text(model)


def test_write_answer_adds_the_selected_code_from_all_pages(fake_model):
    install = CodeBlock(language="bash", text="cargo add tokio")
    example = CodeBlock(language="rust", text="async fn main() {}")
    steps = [
        GuideStep(title=title, explanation="e", sources=[1], code_numbers=numbers)
        for title, numbers in [("a", [1]), ("b", [2, 7]), ("c", [])]
    ]
    model = fake_model(Answer(format="guide", overview=Overview(text="o", sources=[1]), steps=steps))
    notes = [
        page_notes(1).model_copy(update={"code": [install]}),
        page_notes(2),
        page_notes(3).model_copy(update={"code": [example]}),
    ]

    answer = write_answer({"topic": "x", "page_notes": notes})["answer"]

    assert [step.code for step in answer.steps] == [[install], [example], []]
    assert "code 2:\nasync fn main() {}" in prompt_user_text(model)


def test_answer_code_is_hidden_from_the_model_and_code_numbers_from_the_api():
    step_schema = Answer.model_json_schema()["$defs"]["GuideStep"]["properties"]
    step = GuideStep(title="t", explanation="e", sources=[1], code_numbers=[1])

    assert "code_numbers" in step_schema
    assert "code" not in step_schema
    assert "code_numbers" not in step.model_dump()
