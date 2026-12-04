"""Data models shared by the graph nodes."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ResourceKind = Literal["documentation", "tutorial", "article", "course", "video", "reference", "other"]


class SearchHit(BaseModel):
    """One raw web search result."""

    url: str
    title: str
    snippet: str = ""
    query: str = ""


class SearchPlan(BaseModel):
    """LLM output: the web searches to run for a topic."""

    queries: list[str] = Field(description="Distinct web search queries, most useful first.")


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
