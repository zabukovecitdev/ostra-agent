"""Rank step: ask the model which search results are best, and turn its picks into Resources."""

from typing import Literal
from urllib.parse import urlsplit, urlunsplit

from pydantic import BaseModel, Field

from research_agent.llm import ask
from research_agent.search import SearchHit

ResourceKind = Literal["documentation", "tutorial", "article", "course", "video", "reference", "other"]


class Pick(BaseModel):
    """LLM output: one chosen search result, referenced by its index."""

    index: int = Field(description="Index of the candidate in the list you were given.")
    kind: ResourceKind = Field(description="What sort of resource this is.")
    reason: str = Field(description="One sentence on why it is worth reading.")


class Selection(BaseModel):
    """LLM output: the best candidates, best first."""

    picks: list[Pick]


class Resource(BaseModel):
    """A recommended learning resource returned to the user."""

    url: str
    title: str
    kind: ResourceKind
    reason: str


def normalize_url(url: str) -> str:
    """Key used to spot duplicates: drop scheme, 'www.', fragment and trailing slash."""
    parts = urlsplit(url.strip())
    host = parts.netloc.lower().removeprefix("www.")
    return urlunsplit(("", host, parts.path.rstrip("/"), parts.query, ""))


def dedupe(hits: list[SearchHit]) -> list[SearchHit]:
    """Remove results that point to the same page, keeping the first one."""
    seen = set()
    unique = []
    for hit in hits:
        key = normalize_url(hit.url)
        if key not in seen:
            seen.add(key)
            unique.append(hit)
    return unique


def format_candidates(hits: list[SearchHit]) -> str:
    """One numbered line per search result, for the ranking prompt."""
    lines = []
    for index, hit in enumerate(hits):
        lines.append(f"{index}. {hit.title} | {hit.url} | {hit.snippet[:200]}")
    return "\n".join(lines)


def pick_best(topic: str, hits: list[SearchHit], k: int) -> Selection:
    """Ask the model to choose up to `k` of the search results, best first."""
    return ask(Selection, RANK_PROMPT.format(topic=topic, candidates=format_candidates(hits), k=k))


def to_resources(hits: list[SearchHit], selection: Selection, max_links: int) -> list[Resource]:
    """Turn the model's picks into Resources.

    The model refers to results by their index, so it can't invent URLs.
    Indexes that are out of range or already used are skipped.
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


RANK_PROMPT = """You are choosing the best learning resources about: {topic}

Candidates (index. title | url | snippet):
{candidates}

Pick up to {k} candidates that are most useful for learning this topic.
Prefer official docs, reputable authors and in-depth guides.
Skip spam, SEO listicles, paywalled pages, login pages, and near duplicates.
Order them best first, and refer to each one only by its index."""
