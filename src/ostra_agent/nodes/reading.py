import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from langchain_core.runnables.config import ContextThreadPoolExecutor
from langgraph.config import get_stream_writer

from ostra_agent import crawler, llm
from ostra_agent.config import settings
from ostra_agent.errors import UserFacingError
from ostra_agent.models import FetchedSource, NotesContent, PageNotes, Resource
from ostra_agent.nodes.code_blocks import find_code_blocks, format_code_blocks, pick_code_blocks
from ostra_agent.nodes.state import State
from ostra_agent.nodes.texts import clean_texts
from ostra_agent.prompts import EXTRACT_NOTES_PROMPT_NAME

log = logging.getLogger(__name__)

MAX_NOTE_ITEMS = 5
MAX_NOTE_CODE_BLOCKS = 3


def pages_to_fetch(resources: list[Resource]) -> list[tuple[int, Resource]]:
    """Selects the best pages to read. Videos and pages above `RESEARCH_MAX_SOURCES` are not included.

    Args:
        resources: The ranked resources.

    Returns:
        Pairs of the ranked position, which starts at 1, and the resource. Empty if there is no crawler.
    """
    if not settings.ostra_crawler_mcp_url:
        return []
    pages = [
        (position, resource) for position, resource in enumerate(resources, 1) if resource.kind != "video"
    ]

    return pages[: settings.max_sources]


def fetch_sources(state: State) -> dict[str, Any]:
    """Reads the best pages through ostra-crawler, and streams a `read` event for each page.

    A page that fails does not stop the other pages.

    Args:
        state: The graph state. The step reads `resources`.

    Returns:
        The update for `fetched_sources`, in ranked order.
    """
    pages = pages_to_fetch(state.get("resources", []))
    if not pages:
        return {"fetched_sources": []}
    write_event = _progress_writer()
    sources: list[FetchedSource] = []
    with ThreadPoolExecutor(max_workers=settings.max_parallel_fetches) as pool:
        futures = [pool.submit(_read_page, index, resource) for index, resource in pages]
        for future in as_completed(futures):
            source = future.result()
            sources.append(source)
            write_event(_read_event(source, done=len(sources), total=len(pages)))

    return {"fetched_sources": sorted(sources, key=lambda source: source.index)}


def extract_notes(state: State) -> dict[str, Any]:
    """Asks the model for short notes from each page that has text.

    A page that fails does not stop the other pages.

    Args:
        state: The graph state. The step reads `topic` and `fetched_sources`.

    Returns:
        The update for `page_notes`, in ranked order.

    Raises:
        UserFacingError: If there are no notes and Langfuse or the gateway failed.
    """
    pages = [source for source in state.get("fetched_sources", []) if source.markdown.strip()]
    sources = sorted(pages, key=lambda source: source.index)
    if not sources:
        return {"page_notes": []}
    notes: list[PageNotes] = []
    user_facing_errors: list[UserFacingError] = []
    with ContextThreadPoolExecutor(max_workers=settings.max_parallel_fetches) as pool:
        futures = [(source, pool.submit(_notes_from_page, state["topic"], source)) for source in sources]
    for source, future in futures:
        try:
            notes.append(future.result())
        except Exception as error:
            log.warning("could not extract notes for %s: %s", source.url, error)
            if isinstance(error, UserFacingError):
                user_facing_errors.append(error)
    if not notes and user_facing_errors:
        raise user_facing_errors[0]

    return {"page_notes": notes}


def _progress_writer() -> Callable[[dict[str, Any]], None]:
    """Gets the function that streams progress events.

    Returns:
        The LangGraph stream writer. Outside a graph run, a function that does nothing.
    """
    try:
        return get_stream_writer()
    except RuntimeError:
        return lambda _event: None


def _read_event(source: FetchedSource, done: int, total: int) -> dict[str, Any]:
    """Makes the progress event for one page.

    Args:
        source: The page.
        done: The number of completed pages.
        total: The number of all pages.

    Returns:
        The event, with the full Markdown of the page.
    """
    return {
        "event": "read",
        "index": source.index,
        "url": source.url,
        "ok": not source.error,
        "done": done,
        "total": total,
        "markdown": source.markdown,
        "error": source.error,
    }


def _read_page(index: int, resource: Resource) -> FetchedSource:
    """Reads one page. If the crawler is not ready, tries one more time.

    Args:
        index: The ranked position of the page.
        resource: The page to read.

    Returns:
        The page. If it fails, `error` has the cause and `markdown` is empty.
    """
    source = FetchedSource(index=index, url=resource.url, title=resource.title)
    try:
        page = crawler.fetch_page(resource.url)
        if not page.done:
            page = crawler.fetch_page(resource.url)
    except Exception as error:
        log.warning("could not fetch %s: %s", resource.url, error)
        source.error = str(error) or type(error).__name__

        return source
    if not page.done:
        source.error = "Page was not ready in time"
    elif page.status == "failed" or page.error:
        source.error = page.error or "Fetch failed"
    else:
        source.markdown = page.markdown

    return source


def _notes_from_page(topic: str, source: FetchedSource) -> PageNotes:
    """Asks the model for short notes from one page.

    Args:
        topic: The topic of the user.
        source: The page.

    Returns:
        The notes, with the ranked position of the page.

    Raises:
        UserFacingError: If Langfuse or the gateway fails.
        ValueError: If the answer of the model is not correct.
    """
    code_blocks = find_code_blocks(source.markdown)
    content = llm.ask(
        NotesContent,
        EXTRACT_NOTES_PROMPT_NAME,
        topic=topic,
        title=source.title,
        url=source.url,
        markdown=source.markdown[: settings.max_page_chars],
        code=format_code_blocks(code_blocks),
    )

    return PageNotes(
        index=source.index,
        summary=content.summary.strip(),
        key_points=clean_texts(content.key_points)[:MAX_NOTE_ITEMS],
        steps=clean_texts(content.steps)[:MAX_NOTE_ITEMS],
        pitfalls=clean_texts(content.pitfalls)[:MAX_NOTE_ITEMS],
        code=pick_code_blocks(content.code_numbers, code_blocks)[:MAX_NOTE_CODE_BLOCKS],
    )
