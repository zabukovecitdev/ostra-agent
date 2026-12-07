"""The LangGraph workflow: plan queries -> search -> rank -> results."""

from __future__ import annotations

import operator
from typing import Annotated, TypedDict
from urllib.parse import urlsplit, urlunsplit

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from research_agent.config import Settings
from research_agent.llm import OllamaPlanner, OllamaRanker, Planner, Ranker, make_chat_model
from research_agent.models import Resource, SearchHit
from research_agent.search import SearchFn, build_search_service


class State(TypedDict, total=False):
    topic: str
    queries: list[str]
    hits: Annotated[list[SearchHit], operator.add]
    searched: Annotated[list[str], operator.add]
    resources: list[Resource]


class SearchTask(TypedDict):
    query: str


def normalize_url(url: str) -> str:
    """Key used to spot duplicates: drop scheme, 'www.', fragment and trailing slash."""
    parts = urlsplit(url.strip())
    host = parts.netloc.lower().removeprefix("www.")
    return urlunsplit(("", host, parts.path.rstrip("/"), parts.query, ""))


def dedupe(hits: list[SearchHit]) -> list[SearchHit]:
    seen: set[str] = set()
    out: list[SearchHit] = []
    for hit in hits:
        key = normalize_url(hit.url)
        if key not in seen:
            seen.add(key)
            out.append(hit)
    return out


def build_graph(
    planner: Planner,
    ranker: Ranker,
    search: SearchFn | None = None,
    settings: Settings | None = None,
):
    """Wire the graph. `search` defaults to the SearchService built from `settings`."""
    settings = settings or Settings()
    if search is None:
        search = build_search_service(settings)

    def plan(state: State) -> State:
        queries = [q.strip() for q in planner(state["topic"], settings.num_queries) if q.strip()]
        # Always search the plain topic too, in case the model's queries are off.
        queries = list(dict.fromkeys([state["topic"], *queries]))
        return {"queries": queries[: settings.num_queries + 1]}

    def fan_out(state: State) -> list[Send]:
        return [Send("search", {"query": q}) for q in state["queries"]]

    def run_search(task: SearchTask) -> State:
        return {"hits": search(task["query"], settings.results_per_query), "searched": [task["query"]]}

    def rank(state: State) -> State:
        hits = dedupe(state.get("hits", []))
        if not hits:
            return {"resources": []}
        selection = ranker(state["topic"], hits, settings.max_links)
        resources: list[Resource] = []
        used: set[int] = set()
        for pick in selection.picks:
            # Only trust indexes into real search results, so the model can't invent URLs.
            if pick.index in used or not 0 <= pick.index < len(hits):
                continue
            used.add(pick.index)
            hit = hits[pick.index]
            resources.append(Resource(url=hit.url, title=hit.title, kind=pick.kind, reason=pick.reason))
        return {"resources": resources[: settings.max_links]}

    builder = StateGraph(State)
    builder.add_node("plan", plan)
    builder.add_node("search", run_search)
    builder.add_node("rank", rank)
    builder.add_edge(START, "plan")
    builder.add_conditional_edges("plan", fan_out, ["search"])
    builder.add_edge("search", "rank")
    builder.add_edge("rank", END)
    return builder.compile()


def build_ollama_graph(settings: Settings):
    """The graph wired to the configured Ollama server and search providers."""
    model = make_chat_model(settings.ollama_base_url, settings.ollama_model)
    return build_graph(OllamaPlanner(model), OllamaRanker(model), build_search_service(settings), settings)


def find_research_agent(topic: str, settings: Settings | None = None) -> list[Resource]:
    """Run the agent against the configured Ollama server and return ranked resources."""
    settings = settings or Settings.from_env()
    result = build_ollama_graph(settings).invoke({"topic": topic})
    return result["resources"]
