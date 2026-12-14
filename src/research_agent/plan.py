"""Plan step: ask the model which web searches to run for a topic."""

from pydantic import BaseModel, Field

from research_agent.llm import ask


class SearchPlan(BaseModel):
    """LLM output: the web searches to run for a topic."""

    queries: list[str] = Field(description="Distinct web search queries, most useful first.")


def plan_queries(topic: str, k: int) -> list[str]:
    """Ask the model for `k` web search queries about `topic`."""
    return ask(SearchPlan, PLAN_PROMPT.format(topic=topic, k=k)).queries


PLAN_PROMPT = """You help someone learn about a topic by finding the best material on the web.
Topic: {topic}

Write {k} distinct web search queries that together will surface:
official documentation, high quality tutorials or guides, in-depth articles,
and well regarded courses or talks. Keep each query short, like a person would type it."""
