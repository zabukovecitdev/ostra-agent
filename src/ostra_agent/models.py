from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field
from pydantic.json_schema import SkipJsonSchema

ResourceKind = Literal["documentation", "tutorial", "article", "course", "video", "reference", "other"]


class Resource(BaseModel):
    """A link the agent returns: what it is and why it is worth reading."""

    url: str
    title: str
    kind: ResourceKind
    reason: str


class RelatedTopics(BaseModel):
    """The model's answer for the related-topics step."""

    topics: list[str] = Field(description="Short, specific, searchable topic names.")


class SearchPlan(BaseModel):
    """The model's answer for the plan step: the web searches to run."""

    queries: list[str] = Field(description="Distinct web search queries, most useful first.")


class Pick(BaseModel):
    """One candidate the model picked in the rank step."""

    index: int = Field(description="Index of the candidate in the list you were given.")
    kind: ResourceKind = Field(description="What sort of resource this is.")
    reason: str = Field(description="One sentence on why it is worth reading.")


class Selection(BaseModel):
    """The model's answer for the rank step: the candidates it picked, best first."""

    picks: list[Pick]


class FetchedSource(BaseModel):
    """One ranked page read as Markdown through ostra-crawler.

    `index` is the 1-based position of the resource in the ranked list, so later steps can
    cite the same number the user sees in the link list. When the crawl fails, `error` is set
    and `markdown` is empty.
    """

    index: int
    url: str
    title: str
    markdown: str = ""
    error: str = ""


class CodeBlock(BaseModel):
    """A code block or a command, copied from a page without changes."""

    language: str
    text: str


class NotesContent(BaseModel):
    """The model's answer for one page: short notes without the source index.

    List length is not limited here. The extract step keeps at most five items per list.
    """

    summary: str = Field(description="One or two sentences on what the page covers.")
    key_points: list[str] = Field(description="Up to five important facts or ideas.")
    steps: list[str] = Field(description="Up to five practical steps, if any.")
    pitfalls: list[str] = Field(description="Up to five warnings or common mistakes, if any.")
    code_numbers: list[int] = Field(
        default_factory=list,
        description="Up to three numbers of the most useful blocks in <page_code>. Empty if none.",
    )


class PageNotes(BaseModel):
    """Short notes from one fetched page, kept with the ranked source index.

    `index` matches `FetchedSource.index`. The extract step sets it after the model returns
    `NotesContent`. Each list holds at most five items.
    """

    index: int
    summary: str
    key_points: list[str]
    steps: list[str]
    pitfalls: list[str]
    code: list[CodeBlock] = Field(default_factory=list)


class Overview(BaseModel):
    """Opening text of the final answer, with source citations by index.

    The model fills `code_numbers`. The write step then fills `code`, which the model does not see.
    """

    text: str = Field(description="Intro for a guide, or 2-4 sentences for a summary. Never empty.")
    sources: list[int] = Field(description="At least one 1-based index of a page note cited in the overview.")
    code_numbers: list[int] = Field(
        default_factory=list,
        exclude=True,
        description="Numbers of the code blocks in the notes that show this part. Empty if none.",
    )
    code: SkipJsonSchema[list[CodeBlock]] = Field(default_factory=list)


class GuideStep(BaseModel):
    """One step in a learning guide, with source citations by index.

    The model fills `code_numbers`. The write step then fills `code`, which the model does not see.
    """

    title: str = Field(description="Short step title.")
    explanation: str = Field(description="What to learn or do in this step.")
    try_this: str = Field(default="", description="Optional short practice tip.")
    sources: list[int] = Field(description="At least one 1-based index of a page note cited in this step.")
    code_numbers: list[int] = Field(
        default_factory=list,
        exclude=True,
        description="Numbers of the code blocks in the notes that show this part. Empty if none.",
    )
    code: SkipJsonSchema[list[CodeBlock]] = Field(default_factory=list)


class Answer(BaseModel):
    """The model's final answer from all page notes: a guide or a short summary."""

    format: Literal["guide", "summary"] = Field(
        description="guide for how-to or learn queries; summary for short what-is queries."
    )
    overview: Overview
    steps: list[GuideStep] = Field(
        default_factory=list,
        description="3-7 steps for a guide; empty for a summary.",
    )
    next_topics: list[str] = Field(
        default_factory=list,
        description="Related topics to learn next.",
    )


class ResearchRun(BaseModel):
    """One completed search, as the long-term memory keeps it."""

    id: str
    topic: str
    related_topics: list[str]
    resources: list[Resource]
    fetched_sources: list[FetchedSource]
    answer: Answer | None
    created_at: datetime


class ThreadSummary(BaseModel):
    """One line in the list of threads. The title is the topic of the first search."""

    id: str
    title: str
    updated_at: datetime


class Thread(BaseModel):
    """A thread with its searches. The oldest search is first."""

    id: str
    title: str
    runs: list[ResearchRun]
