import contextvars
import logging
import operator
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from typing import Annotated, Any, TypedDict
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

from langchain_core.runnables import RunnableConfig
from langgraph.config import get_stream_writer
from langgraph.store.base import BaseStore
from langgraph.types import Send

from ostra_agent.config import settings
from ostra_agent.crawler import fetch_page
from ostra_agent.errors import UserFacingError
from ostra_agent.llm import BAD_ANSWER_ERRORS, ask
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
from ostra_agent.search import SearchHit, search_web

log = logging.getLogger(__name__)

# Related topics should be varied, so this step lets the model be more creative.
# The other steps use temperature 0 for repeatable answers.
RELATED_TOPICS_TEMPERATURE = 0.8
GUIDE_MIN_STEPS = 3
GUIDE_MAX_STEPS = 7


class ResearchInput(TypedDict):
    """What a run starts with: the topic and how many links to return."""

    topic: str
    max_links: int


class State(TypedDict):
    """The values the graph steps share. Each step returns the keys it changes."""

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
    """The input of one parallel search.

    `send_to_search` builds one of these per query.
    """

    query: str


def expand_topics(state: State) -> dict[str, Any]:
    """Asks the model for topics to learn together with the topic of the user.

    Related topics are optional. When the model's answer cannot be parsed, the step logs a
    warning and the agent searches the topic alone. When Langfuse or the gateway fails, the run stops.

    Args:
        state: The graph state. The step reads `topic`.

    Returns:
        The update for `related_topics`: unique, non-blank topics that do not repeat the topic.
    """
    topic = state["topic"]
    k = settings.num_related_topics
    if k <= 0:
        return {"related_topics": []}
    try:
        suggestions = ask(
            RelatedTopics,
            RELATED_TOPICS_PROMPT_NAME,
            temperature=RELATED_TOPICS_TEMPERATURE,
            topic=topic,
            k=k,
        ).topics
    except BAD_ANSWER_ERRORS as error:
        log.warning("could not get related topics for %r: %s", topic, error)
        return {"related_topics": []}
    related = [t.strip() for t in suggestions]
    related = [t for t in dict.fromkeys(related) if t and t.lower() != topic.lower()]
    return {"related_topics": related[:k]}


def plan(state: State) -> dict[str, Any]:
    """Asks the model which web searches to run.

    The plan always includes the plain topic, in case the model's queries are wrong,
    and each related topic.

    Args:
        state: The graph state. The step reads `topic` and `related_topics`.

    Returns:
        The update for `queries`: unique queries, in order.
    """
    topic = state["topic"]
    related = state.get("related_topics", [])
    k = settings.num_queries
    queries = [q.strip() for q in ask(SearchPlan, PLAN_PROMPT_NAME, topic=topic, k=k).queries]
    queries = [q for q in queries if q][:k]
    return {"queries": list(dict.fromkeys([topic, *queries, *related]))}


def send_to_search(state: State) -> list[Send]:
    """Starts one search step per query. LangGraph runs them in parallel.

    Args:
        state: The graph state. The step reads `queries`.

    Returns:
        One `Send` to the search step for each query.
    """
    return [Send("search", {"query": query}) for query in state["queries"]]


def run_search(state: SearchTask) -> dict[str, Any]:
    """Searches the web for one query.

    Args:
        state: The input from `send_to_search`, with the key `query`.

    Returns:
        The update for `hits` and `searched`. LangGraph adds them to the values of the other searches.
    """
    query = state["query"]
    hits = search_web(query, settings.results_per_query)
    return {"hits": hits, "searched": [query]}


def rank(state: State) -> dict[str, Any]:
    """Asks the model to pick the best search results.

    Args:
        state: The graph state. The step reads `topic`, `max_links` and `hits`.

    Returns:
        The update for `resources`: the picked results, best first. Empty when there are no hits.
    """
    hits = dedupe(state.get("hits", []))
    if not hits:
        return {"resources": []}

    max_links = state["max_links"]
    candidates = format_candidates(hits)
    selection = ask(Selection, RANK_PROMPT_NAME, topic=state["topic"], candidates=candidates, k=max_links)
    return {"resources": to_resources(hits, selection, max_links)}


def fetch_sources(state: State) -> dict[str, Any]:
    """Reads the top ranked pages as Markdown through ostra-crawler.

    Skips videos and pages beyond `RESEARCH_MAX_SOURCES`. When `OSTRA_CRAWLER_MCP_URL` is unset,
    returns no sources so the run keeps today's behaviour. A failed or slow page is recorded with
    an error and does not stop the others. Progress is streamed as custom `read` events that
    include `index`, the full crawled `markdown` (not capped here), and `error`.

    Args:
        state: The graph state. The step reads `resources`.

    Returns:
        The update for `fetched_sources`: one entry per attempted page, ordered by source index.
    """
    if not settings.ostra_crawler_mcp_url:
        return {"fetched_sources": []}

    targets = pages_to_fetch(state.get("resources", []), settings.max_sources)
    if not targets:
        return {"fetched_sources": []}

    writer = progress_writer()
    total = len(targets)
    fetched: list[FetchedSource] = []
    done = 0
    with ThreadPoolExecutor(max_workers=settings.max_parallel_fetches) as pool:
        futures = [pool.submit(read_ranked_page, index, resource) for index, resource in targets]
        for future in as_completed(futures):
            source = future.result()
            done += 1
            writer(
                {
                    "event": "read",
                    "index": source.index,
                    "url": source.url,
                    "ok": not source.error,
                    "done": done,
                    "total": total,
                    "markdown": source.markdown,
                    "error": source.error,
                }
            )
            fetched.append(source)
    fetched.sort(key=lambda source: source.index)
    return {"fetched_sources": fetched}


def extract_notes(state: State) -> dict[str, Any]:
    """Turns each successfully fetched page into short notes with one model call per page.

    Pages with a fetch error or empty Markdown are skipped. Calls run in parallel. A page
    whose model call fails is dropped; the others are kept. When no notes are produced and
    at least one call failed with a `UserFacingError` (gateway or Langfuse), that error is
    raised so the user sees it. If several such errors occur, the one from the lowest source
    index is raised. Lists are cut to five items.

    Args:
        state: The graph state. The step reads `topic` and `fetched_sources`.

    Returns:
        The update for `page_notes`: notes with their source index, ordered by that index.

    Raises:
        UserFacingError: When no notes are produced and at least one page failed with a
            gateway or Langfuse error.
    """
    sources = [
        source for source in state.get("fetched_sources", []) if not source.error and source.markdown.strip()
    ]
    if not sources:
        return {"page_notes": []}

    topic = state["topic"]
    notes: list[PageNotes] = []
    shared_errors: list[tuple[int, UserFacingError]] = []
    with ThreadPoolExecutor(max_workers=settings.max_parallel_fetches) as pool:
        # Each worker needs its own copy of the calling thread's contextvars so LangGraph's
        # runnable config and the Langfuse callback stay attached to the model calls.
        futures = {
            pool.submit(contextvars.copy_context().run, notes_from_page, topic, source): source
            for source in sources
        }
        for future in as_completed(futures):
            try:
                page_notes = future.result()
            except UserFacingError as error:
                source = futures[future]
                log.warning("could not extract notes for %s: %s", source.url, error)
                shared_errors.append((source.index, error))
                continue
            except Exception as error:
                source = futures[future]
                log.warning("could not extract notes for %s: %s", source.url, error)
                continue
            if page_notes is not None:
                notes.append(page_notes)
    if not notes and shared_errors:
        raise min(shared_errors, key=lambda item: item[0])[1]
    notes.sort(key=lambda item: item.index)
    return {"page_notes": notes}


def write_answer(state: State) -> dict[str, Any]:
    """Writes one final guide or summary from all page notes.

    Skips when there are no notes (crawler off or every page failed). Drops source
    indexes that are not in the notes. When the model gives no next topics, reuses
    the related topics from earlier in the run. A bad model answer, a gateway or
    Langfuse failure, an overview with no valid citations, or a guide with fewer
    than three cited steps, leaves no answer and keeps the ranked links so
    remember can still run.

    Args:
        state: The graph state. The step reads `topic`, `page_notes` and `related_topics`.

    Returns:
        The update for `answer`: a cleaned Answer, or None when skipped or unusable.
    """
    notes = state.get("page_notes", [])
    if not notes:
        return {"answer": None}

    allowed = {item.index for item in notes}
    try:
        draft = ask(
            Answer,
            WRITE_ANSWER_PROMPT_NAME,
            topic=state["topic"],
            notes=format_notes(notes),
        )
    except (*BAD_ANSWER_ERRORS, UserFacingError) as error:
        log.warning("could not write answer for %r: %s", state["topic"], error)
        return {"answer": None}

    related = state.get("related_topics", [])
    return {"answer": clean_answer(draft, allowed, related)}


def format_notes(notes: list[PageNotes]) -> str:
    """Writes page notes as numbered blocks for the write-answer prompt.

    Args:
        notes: Notes with their source indexes.

    Returns:
        One block per page, starting with the source index.
    """
    blocks = []
    for item in notes:
        lines = [
            f"[{item.index}] summary: {item.summary}",
            "key_points: " + (", ".join(item.key_points) or "(none)"),
            "steps: " + (", ".join(item.steps) or "(none)"),
            "pitfalls: " + (", ".join(item.pitfalls) or "(none)"),
        ]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def clean_answer(draft: Answer, allowed: set[int], related_topics: list[str]) -> Answer | None:
    """Keeps only real source indexes and fills empty next topics from related topics.

    Args:
        draft: The model's answer.
        allowed: Source indexes that exist in the page notes.
        related_topics: Fallback topics when the model gives none.

    Returns:
        A cleaned answer, or None when the draft cannot be kept with real citations.
        The overview must have non-empty text and cite at least one real note index
        for both guides and summaries. A guide keeps three to seven steps that each
        cite at least one real note index. Steps with no valid citation are dropped
        before the seven-step cap. A short guide is not rewritten as a summary,
        because the overview was written for steps that are no longer shown.
    """
    overview = Overview(
        text=draft.overview.text.strip(),
        sources=keep_source_indexes(draft.overview.sources, allowed),
    )
    if not overview.text or not overview.sources:
        return None
    steps: list[GuideStep] = []
    if draft.format == "guide":
        for step in draft.steps:
            title = step.title.strip()
            explanation = step.explanation.strip()
            sources = keep_source_indexes(step.sources, allowed)
            if not title or not explanation or not sources:
                continue
            steps.append(
                GuideStep(
                    title=title,
                    explanation=explanation,
                    try_this=step.try_this.strip(),
                    sources=sources,
                )
            )
            if len(steps) == GUIDE_MAX_STEPS:
                break
        if len(steps) < GUIDE_MIN_STEPS:
            return None
    next_topics = [topic.strip() for topic in draft.next_topics if topic and topic.strip()]
    if not next_topics:
        next_topics = [topic.strip() for topic in related_topics if topic and topic.strip()]
    return Answer(
        format=draft.format,
        overview=overview,
        steps=steps if draft.format == "guide" else [],
        next_topics=next_topics,
    )


def keep_source_indexes(indexes: list[int], allowed: set[int]) -> list[int]:
    """Keeps source indexes that exist in the notes, in order, without repeats.

    Args:
        indexes: Indexes the model cited.
        allowed: Indexes that exist in the page notes.

    Returns:
        The valid indexes only. Empty when none of the cited indexes are real.
    """
    kept: list[int] = []
    seen: set[int] = set()
    for index in indexes:
        if index in allowed and index not in seen:
            seen.add(index)
            kept.append(index)
    return kept


def notes_from_page(topic: str, source: FetchedSource) -> PageNotes | None:
    """Asks the model for short notes from one fetched page.

    Args:
        topic: The learner's topic.
        source: A successfully fetched page.

    Returns:
        Notes with the source index, or None when the model answer cannot be parsed.

    Raises:
        UserFacingError: When Langfuse or the gateway fails for this call. The extract step
            drops the page when other pages succeed, and re-raises when no notes remain and
            at least one such error occurred.
    """
    markdown = source.markdown[: settings.max_page_chars]
    try:
        content = ask(
            NotesContent,
            EXTRACT_NOTES_PROMPT_NAME,
            topic=topic,
            title=source.title,
            url=source.url,
            markdown=markdown,
        )
    except BAD_ANSWER_ERRORS as error:
        log.warning("could not extract notes for %s: %s", source.url, error)
        return None
    return PageNotes(
        index=source.index,
        summary=content.summary.strip(),
        key_points=short_list(content.key_points),
        steps=short_list(content.steps),
        pitfalls=short_list(content.pitfalls),
    )


def short_list(items: list[str]) -> list[str]:
    """Keeps at most five non-blank list items, in order.

    Args:
        items: The raw list from the model.

    Returns:
        Up to five stripped, non-empty strings.
    """
    cleaned = [item.strip() for item in items if item and item.strip()]
    return cleaned[:5]


def progress_writer() -> Callable[[dict[str, Any]], None]:
    """Returns the LangGraph stream writer, or a no-op outside a graph run.

    Returns:
        A callable that accepts one custom stream payload.
    """
    try:
        return get_stream_writer()
    except RuntimeError:
        return lambda _payload: None


def pages_to_fetch(resources: list[Resource], max_sources: int) -> list[tuple[int, Resource]]:
    """Picks the top ranked pages to read, skipping videos.

    Args:
        resources: The ranked resources, best first.
        max_sources: How many pages to read at most.

    Returns:
        Pairs of (1-based ranked index, resource), in ranked order, up to `max_sources`.
    """
    targets: list[tuple[int, Resource]] = []
    for position, resource in enumerate(resources, start=1):
        if resource.kind == "video":
            continue
        targets.append((position, resource))
        if len(targets) >= max_sources:
            break
    return targets


def read_ranked_page(index: int, resource: Resource) -> FetchedSource:
    """Fetches one ranked page, retrying once when the crawler is not done yet.

    Args:
        index: The 1-based position of the resource in the ranked list.
        resource: The ranked resource to read.

    Returns:
        The fetched source. On failure, `error` is set and `markdown` is empty.
    """
    try:
        page = fetch_page(resource.url)
        if not page.done:
            page = fetch_page(resource.url)
    except Exception as error:
        log.warning("could not fetch %s: %s", resource.url, error)
        return FetchedSource(
            index=index,
            url=resource.url,
            title=resource.title,
            error=str(error) or type(error).__name__,
        )

    if not page.done:
        return FetchedSource(
            index=index,
            url=resource.url,
            title=resource.title,
            error="Page was not ready in time",
        )
    if page.status == "failed" or page.error:
        return FetchedSource(
            index=index,
            url=resource.url,
            title=resource.title,
            error=page.error or "Fetch failed",
        )
    return FetchedSource(index=index, url=resource.url, title=resource.title, markdown=page.markdown)


def remember(state: State, config: RunnableConfig, *, store: BaseStore) -> dict[str, Any]:
    """Saves the finished run in the store, under the user it belongs to.

    Args:
        state: The graph state. The step reads `topic`, `related_topics` and `resources`.
        config: The run config, with `user_id` and `thread_id` under `configurable`.
        store: The long-term memory, injected by LangGraph.

    Returns:
        No state update.
    """
    configurable = config.get("configurable") or {}
    user_id = str(configurable.get("user_id") or settings.user_id)
    thread_id = configurable.get("thread_id")
    if not isinstance(thread_id, str) or not thread_id:
        thread_id = str(uuid4())
    memory = {
        "topic": state["topic"],
        "related_topics": state.get("related_topics", []),
        "resources": [resource.model_dump() for resource in state.get("resources", [])],
        "created_at": datetime.now(UTC).isoformat(),
    }
    store.put(research_namespace(user_id), thread_id, memory)
    return {}


def dedupe(hits: list[SearchHit]) -> list[SearchHit]:
    """Removes results that point to the same page.

    Args:
        hits: The search results, in order.

    Returns:
        The results with the first result for each page only.
    """
    seen = set()
    unique = []
    for hit in hits:
        key = normalize_url(hit.url)
        if key not in seen:
            seen.add(key)
            unique.append(hit)
    return unique


def format_candidates(hits: list[SearchHit]) -> str:
    """Writes the search results as numbered lines for the ranking prompt.

    Args:
        hits: The search results.

    Returns:
        One line per result: index, title, URL and the first 200 characters of the snippet.
    """
    lines = []
    for index, hit in enumerate(hits):
        lines.append(f"{index}. {hit.title} | {hit.url} | {hit.snippet[:200]}")
    return "\n".join(lines)


def to_resources(hits: list[SearchHit], selection: Selection, max_links: int) -> list[Resource]:
    """Turns the model's picks into resources.

    The model refers to results by their index, so it cannot invent URLs.
    The function skips indexes that are out of range or already used.

    Args:
        hits: The search results the model saw.
        selection: The model's picks.
        max_links: The maximum number of resources to return.

    Returns:
        The picked resources, in the model's order.
    """
    resources = []
    used = set()
    for pick in selection.picks:
        if pick.index in used or not 0 <= pick.index < len(hits):
            continue
        used.add(pick.index)
        hit = hits[pick.index]
        resources.append(Resource(url=hit.url, title=hit.title, kind=pick.kind, reason=pick.reason))
    return resources[:max_links]


def normalize_url(url: str) -> str:
    """Makes a key that finds duplicate pages.

    Args:
        url: The URL of a search result.

    Returns:
        The URL without scheme, "www.", fragment and trailing slash, with a lowercase host.
    """
    parts = urlsplit(url.strip())
    host = parts.netloc.lower().removeprefix("www.")
    return urlunsplit(("", host, parts.path.rstrip("/"), parts.query, ""))
