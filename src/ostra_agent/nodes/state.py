import operator
from typing import Annotated, TypedDict

from ostra_agent.models import Answer, FetchedSource, PageNotes, Resource
from ostra_agent.search import SearchHit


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
