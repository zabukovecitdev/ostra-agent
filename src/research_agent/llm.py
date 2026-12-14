"""What we ask the Ollama model: related topics, which searches to run, and which results are best."""

from langchain_ollama import ChatOllama

from research_agent import config
from research_agent.models import RelatedTopics, SearchHit, SearchPlan, Selection
from research_agent.prompts import PLAN_PROMPT, RANK_PROMPT, RELATED_TOPICS


def get_model() -> ChatOllama:
    """The chat model on our Ollama server. temperature=0 makes its answers as repeatable as possible."""
    return ChatOllama(base_url=config.OLLAMA_BASE_URL, model=config.OLLAMA_MODEL, temperature=0)


def plan_queries(topic: str, k: int) -> list[str]:
    """Ask the model for `k` web search queries about `topic`."""
    model = get_model().with_structured_output(SearchPlan)
    plan = model.invoke(PLAN_PROMPT.format(topic=topic, k=k))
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


def pick_related_topics(topic: str, k: int) -> list[str]:
    """Ask the model for `k` topics worth learning alongside `topic`."""
    model = get_model().with_structured_output(RelatedTopics)
    return model.invoke(RELATED_TOPICS.format(topic=topic, k=k)).topics
