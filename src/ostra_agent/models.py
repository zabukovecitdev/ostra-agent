from typing import Literal

from pydantic import BaseModel, Field

ResourceKind = Literal["documentation", "tutorial", "article", "course", "video", "reference", "other"]


class Resource(BaseModel):
    url: str
    title: str
    kind: ResourceKind
    reason: str


class RelatedTopics(BaseModel):
    topics: list[str] = Field(description="Short, specific, searchable topic names.")


class SearchPlan(BaseModel):
    queries: list[str] = Field(description="Distinct web search queries, most useful first.")


class Pick(BaseModel):
    index: int = Field(description="Index of the candidate in the list you were given.")
    kind: ResourceKind = Field(description="What sort of resource this is.")
    reason: str = Field(description="One sentence on why it is worth reading.")


class Selection(BaseModel):
    picks: list[Pick]
