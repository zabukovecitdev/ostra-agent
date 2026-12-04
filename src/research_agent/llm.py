"""The two LLM steps, backed by an Ollama chat model."""

from __future__ import annotations

from typing import Protocol

from langchain_core.language_models import BaseChatModel

from research_agent.models import SearchHit, SearchPlan, Selection

PLAN_PROMPT = """You help someone learn about a topic by finding the best material on the web.
Topic: {topic}

Write {n} distinct web search queries that together will surface:
official documentation, high quality tutorials or guides, in-depth articles,
and well regarded courses or talks. Keep each query short, like a person would type it."""

RANK_PROMPT = """You are choosing the best learning resources about: {topic}

Candidates (index. title | url | snippet):
{candidates}

Pick up to {k} candidates that are most useful for learning this topic.
Prefer official docs, reputable authors and in-depth guides.
Skip spam, SEO listicles, paywalled pages, login pages, and near duplicates.
Order them best first, and refer to each one only by its index."""


class Planner(Protocol):
    def __call__(self, topic: str, n: int) -> list[str]: ...


class Ranker(Protocol):
    def __call__(self, topic: str, hits: list[SearchHit], k: int) -> Selection: ...


def format_candidates(hits: list[SearchHit]) -> str:
    return "\n".join(f"{i}. {h.title} | {h.url} | {h.snippet[:200]}" for i, h in enumerate(hits))


class OllamaPlanner:
    def __init__(self, model: BaseChatModel) -> None:
        self._chain = model.with_structured_output(SearchPlan)

    def __call__(self, topic: str, n: int) -> list[str]:
        plan = self._chain.invoke(PLAN_PROMPT.format(topic=topic, n=n))
        return plan.queries


class OllamaRanker:
    def __init__(self, model: BaseChatModel) -> None:
        self._chain = model.with_structured_output(Selection)

    def __call__(self, topic: str, hits: list[SearchHit], k: int) -> Selection:
        prompt = RANK_PROMPT.format(topic=topic, candidates=format_candidates(hits), k=k)
        return self._chain.invoke(prompt)


def make_chat_model(base_url: str, model: str) -> BaseChatModel:
    from langchain_ollama import ChatOllama

    return ChatOllama(base_url=base_url, model=model, temperature=0)
