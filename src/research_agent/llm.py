"""The two questions we ask the Ollama model: which searches to run, and which results are best."""

from langchain_ollama import ChatOllama

from research_agent import config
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


def get_model() -> ChatOllama:
    """The chat model on our Ollama server. temperature=0 makes its answers as repeatable as possible."""
    return ChatOllama(base_url=config.OLLAMA_BASE_URL, model=config.OLLAMA_MODEL, temperature=0)


def plan_queries(topic: str, n: int) -> list[str]:
    """Ask the model for `n` web search queries about `topic`."""
    # with_structured_output makes the model answer with a SearchPlan object instead of free text.
    model = get_model().with_structured_output(SearchPlan)
    plan = model.invoke(PLAN_PROMPT.format(topic=topic, n=n))
    return plan.queries


def format_candidates(hits: list[SearchHit]) -> str:
    """One numbered line per search result, for the ranking prompt."""
    lines = []
    for index, hit in enumerate(hits):
        lines.append(f"{index}. {hit.title} | {hit.url} | {hit.snippet[:200]}")
    return "\n".join(lines)


def pick_best(topic: str, hits: list[SearchHit], k: int) -> Selection:
    """Ask the model to choose up to `k` of the search results, best first."""
    model = get_model().with_structured_output(Selection)
    prompt = RANK_PROMPT.format(topic=topic, candidates=format_candidates(hits), k=k)
    return model.invoke(prompt)
