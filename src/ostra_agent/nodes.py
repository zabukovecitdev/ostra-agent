import logging
import operator
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from typing import Annotated, Any, TypedDict
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

from langchain_core.runnables import RunnableConfig
from langchain_core.runnables.config import ContextThreadPoolExecutor
from langgraph.config import get_stream_writer
from langgraph.store.base import BaseStore
from langgraph.types import Send

from ostra_agent import crawler, llm, search
from ostra_agent.config import settings
from ostra_agent.errors import UserFacingError
from ostra_agent.memory import research_namespace
from ostra_agent.models import (
    Answer,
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
from ostra_agent.prompts import (
    EXTRACT_NOTES_PROMPT_NAME,
    PLAN_PROMPT_NAME,
    RANK_PROMPT_NAME,
    RELATED_TOPICS_PROMPT_NAME,
    WRITE_ANSWER_PROMPT_NAME,
)
from ostra_agent.search import SearchHit

log = logging.getLogger(__name__)

RELATED_TOPICS_TEMPERATURE = 0.8
MAX_SNIPPET_LENGTH = 200
MAX_NOTE_ITEMS = 5
GUIDE_MIN_STEPS = 3
GUIDE_MAX_STEPS = 7


class ResearchInput(TypedDict):
    """The input of one run."""

    topic: str
    max_links: int


class State(TypedDict):
    """The values that the graph steps share. Each step returns the keys that it changes."""

    topic: str
    max_links: int
    related_topics: list[str]
    queries: list[str]
    hits: Annotated[list[SearchHit], operator.add]
    searched: Annotated[list[str], operator.add]
    resources: list[Resource]
    fetched_sources: list[FetchedSource]
    page_notes: list[PageNotes]
    answer: Answer | None


class SearchTask(TypedDict):
    """The input of one parallel search."""

    query: str


def expand_topics(state: State) -> dict[str, Any]:
    """Asks the model for topics that are related to the topic of the user.

    If the model gives a bad answer, the run continues without related topics.

    Args:
        state: The graph state. The step reads `topic`.

    Returns:
        The update for `related_topics`.

    Raises:
        UserFacingError: If Langfuse or the gateway fails.
    """
    topic = state["topic"]
    count = settings.num_related_topics
    if count <= 0:
        return {"related_topics": []}
    try:
        answer = llm.ask(
            RelatedTopics,
            RELATED_TOPICS_PROMPT_NAME,
            temperature=RELATED_TOPICS_TEMPERATURE,
            topic=topic,
            k=count,
        )
    except llm.BAD_ANSWER_ERRORS as error:
        log.warning("could not get related topics for %r: %s", topic, error)

        return {"related_topics": []}
    names = dict.fromkeys(_clean_texts(answer.topics))
    related = [name for name in names if name.lower() != topic.lower()]

    return {"related_topics": related[:count]}


def plan(state: State) -> dict[str, Any]:
    """Asks the model which web searches to run.

    The plan always contains the topic and each related topic.

    Args:
        state: The graph state. The step reads `topic` and `related_topics`.

    Returns:
        The update for `queries`. Each query occurs one time.

    Raises:
        UserFacingError: If Langfuse or the gateway fails.
    """
    topic = state["topic"]
    count = settings.num_queries
    answer = llm.ask(SearchPlan, PLAN_PROMPT_NAME, topic=topic, k=count)
    written = _clean_texts(answer.queries)[:count]

    return {"queries": list(dict.fromkeys([topic, *written, *state.get("related_topics", [])]))}


def send_to_search(state: State) -> list[Send]:
    """Starts one search step for each query. LangGraph runs them in parallel.

    Args:
        state: The graph state. The step reads `queries`.

    Returns:
        One `Send` for each query.
    """
    return [Send("search", {"query": query}) for query in state["queries"]]


def run_search(state: SearchTask) -> dict[str, Any]:
    """Searches the web for one query.

    Args:
        state: The input from `send_to_search`.

    Returns:
        The update for `hits` and `searched`. LangGraph adds the results of all searches.
    """
    query = state["query"]

    return {"hits": search.search_web(query, settings.results_per_query), "searched": [query]}


def rank(state: State) -> dict[str, Any]:
    """Asks the model to select the best search results.

    Args:
        state: The graph state. The step reads `topic`, `max_links` and `hits`.

    Returns:
        The update for `resources`, with the best result first.

    Raises:
        UserFacingError: If Langfuse or the gateway fails.
    """
    hits = _remove_duplicates(state.get("hits", []))
    if not hits:
        return {"resources": []}
    max_links = state["max_links"]
    selection = llm.ask(
        Selection,
        RANK_PROMPT_NAME,
        topic=state["topic"],
        candidates=_format_candidates(hits),
        k=max_links,
    )

    return {"resources": _to_resources(hits, selection)[:max_links]}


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


def write_answer(state: State) -> dict[str, Any]:
    """Asks the model for one guide or summary from all page notes.

    If this step fails, the run continues and keeps the ranked links.

    Args:
        state: The graph state. The step reads `topic`, `page_notes` and `related_topics`.

    Returns:
        The update for `answer`. The value is None if there is no usable answer.
    """
    notes = state.get("page_notes", [])
    if not notes:
        return {"answer": None}
    try:
        draft = llm.ask(Answer, WRITE_ANSWER_PROMPT_NAME, topic=state["topic"], notes=_format_notes(notes))
    except (*llm.BAD_ANSWER_ERRORS, UserFacingError) as error:
        log.warning("could not write answer for %r: %s", state["topic"], error)

        return {"answer": None}
    note_indexes = {page_notes.index for page_notes in notes}

    return {"answer": _clean_answer(draft, note_indexes, state.get("related_topics", []))}


def remember(state: State, config: RunnableConfig, *, store: BaseStore) -> dict[str, Any]:
    """Saves the completed run in the long-term memory of the user.

    Args:
        state: The graph state. The step reads `topic`, `related_topics` and `resources`.
        config: The run configuration, with `user_id` and `thread_id`.
        store: The long-term memory. LangGraph supplies it.

    Returns:
        An empty update.
    """
    configurable = config.get("configurable", {})
    user_id = str(configurable.get("user_id") or settings.user_id)
    thread_id = str(configurable.get("thread_id") or uuid4())
    memory = {
        "topic": state["topic"],
        "related_topics": state.get("related_topics", []),
        "resources": [resource.model_dump() for resource in state.get("resources", [])],
        "created_at": datetime.now(UTC).isoformat(),
    }
    store.put(research_namespace(user_id), thread_id, memory)

    return {}


def _remove_duplicates(hits: list[SearchHit]) -> list[SearchHit]:
    """Keeps the first search result for each page.

    Args:
        hits: The search results.

    Returns:
        The search results without duplicate pages.
    """
    unique: dict[str, SearchHit] = {}
    for hit in hits:
        unique.setdefault(_page_key(hit.url), hit)

    return list(unique.values())


def _page_key(url: str) -> str:
    """Makes a key that is the same for all URLs of one page.

    Args:
        url: The URL of a search result.

    Returns:
        The URL without the scheme, "www.", the fragment and the last slash.
    """
    parts = urlsplit(url.strip())
    host = parts.netloc.lower().removeprefix("www.")

    return urlunsplit(("", host, parts.path.rstrip("/"), parts.query, ""))


def _format_candidates(hits: list[SearchHit]) -> str:
    """Writes the search results as numbered lines for the prompt.

    Args:
        hits: The search results.

    Returns:
        One line for each result.
    """
    return "\n".join(
        f"{index}. {hit.title} | {hit.url} | {hit.snippet[:MAX_SNIPPET_LENGTH]}"
        for index, hit in enumerate(hits)
    )


def _to_resources(hits: list[SearchHit], selection: Selection) -> list[Resource]:
    """Changes the selection of the model into resources.

    The model selects by index. Thus it cannot invent a URL.

    Args:
        hits: The search results that the model received.
        selection: The selection of the model.

    Returns:
        The selected resources. Incorrect and duplicate indexes are not included.
    """
    resources: dict[int, Resource] = {}
    for pick in selection.picks:
        if pick.index in resources or not 0 <= pick.index < len(hits):
            continue
        hit = hits[pick.index]
        resources[pick.index] = Resource(url=hit.url, title=hit.title, kind=pick.kind, reason=pick.reason)

    return list(resources.values())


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
    content = llm.ask(
        NotesContent,
        EXTRACT_NOTES_PROMPT_NAME,
        topic=topic,
        title=source.title,
        url=source.url,
        markdown=source.markdown[: settings.max_page_chars],
    )

    return PageNotes(
        index=source.index,
        summary=content.summary.strip(),
        key_points=_clean_texts(content.key_points)[:MAX_NOTE_ITEMS],
        steps=_clean_texts(content.steps)[:MAX_NOTE_ITEMS],
        pitfalls=_clean_texts(content.pitfalls)[:MAX_NOTE_ITEMS],
    )


def _format_notes(notes: list[PageNotes]) -> str:
    """Writes the page notes as numbered blocks for the prompt.

    Args:
        notes: The notes from all pages.

    Returns:
        One block for each page. Each block starts with the source index.
    """
    return "\n\n".join(
        f"[{page_notes.index}] summary: {page_notes.summary}\n"
        f"key_points: {', '.join(page_notes.key_points) or '(none)'}\n"
        f"steps: {', '.join(page_notes.steps) or '(none)'}\n"
        f"pitfalls: {', '.join(page_notes.pitfalls) or '(none)'}"
        for page_notes in notes
    )


def _clean_answer(draft: Answer, note_indexes: set[int], related_topics: list[str]) -> Answer | None:
    """Removes incorrect sources from the answer, and adds the missing next topics.

    Args:
        draft: The answer of the model.
        note_indexes: The source indexes that exist.
        related_topics: The next topics to use if the model gives none.

    Returns:
        The clean answer. None if the overview has no text or no correct source, or if a guide
        has too few steps.
    """
    overview = Overview(
        text=draft.overview.text.strip(),
        sources=_keep_known_sources(draft.overview.sources, note_indexes),
    )
    if not overview.text or not overview.sources:
        return None
    steps = _clean_steps(draft.steps, note_indexes) if draft.format == "guide" else []
    if draft.format == "guide" and len(steps) < GUIDE_MIN_STEPS:
        return None

    return Answer(
        format=draft.format,
        overview=overview,
        steps=steps,
        next_topics=_clean_texts(draft.next_topics) or _clean_texts(related_topics),
    )


def _clean_steps(steps: list[GuideStep], note_indexes: set[int]) -> list[GuideStep]:
    """Keeps the guide steps that have a title, an explanation and a correct source.

    Args:
        steps: The steps from the model.
        note_indexes: The source indexes that exist.

    Returns:
        A maximum of `GUIDE_MAX_STEPS` clean steps.
    """
    cleaned = [
        GuideStep(
            title=step.title.strip(),
            explanation=step.explanation.strip(),
            try_this=step.try_this.strip(),
            sources=_keep_known_sources(step.sources, note_indexes),
        )
        for step in steps
    ]
    complete = [step for step in cleaned if step.title and step.explanation and step.sources]

    return complete[:GUIDE_MAX_STEPS]


def _keep_known_sources(sources: list[int], note_indexes: set[int]) -> list[int]:
    """Removes duplicate source indexes and indexes that do not exist.

    Args:
        sources: The source indexes from the model.
        note_indexes: The source indexes that exist.

    Returns:
        The correct indexes in the same order.
    """
    return [index for index in dict.fromkeys(sources) if index in note_indexes]


def _clean_texts(texts: list[str]) -> list[str]:
    """Removes blank texts and the spaces around each text.

    Args:
        texts: The texts from the model.

    Returns:
        The clean texts in the same order.
    """
    return [text.strip() for text in texts if text.strip()]
