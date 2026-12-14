import importlib

from research_agent import config, llm
from research_agent.models import RelatedTopics, SearchHit, SearchPlan, Selection


def test_config_reads_environment(monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "qwen3:8b")
    monkeypatch.setenv("LL_MAX_LINKS", "3")
    monkeypatch.setenv("SEARCH_PROVIDERS", " DuckDuckGo , searxng ")
    monkeypatch.setenv("SEARXNG_URL", "http://searxng:8080")
    monkeypatch.setenv("SEARCH_TIMEOUT", "4.5")
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    try:
        importlib.reload(config)  # read the environment again
        assert config.OLLAMA_MODEL == "qwen3:8b"
        assert config.MAX_LINKS == 3
        assert config.OLLAMA_BASE_URL == "https://ollama.example.com"
        assert config.SEARCH_PROVIDERS == ["duckduckgo", "searxng"]
        assert config.SEARXNG_URL == "http://searxng:8080"
        assert config.SEARCH_TIMEOUT == 4.5
    finally:
        monkeypatch.undo()
        importlib.reload(config)  # back to the real environment for the other tests


def test_config_defaults_search_order(monkeypatch):
    monkeypatch.setenv("SEARCH_PROVIDERS", "")
    monkeypatch.delenv("SEARXNG_URL", raising=False)
    try:
        importlib.reload(config)
        assert config.SEARCH_PROVIDERS == ["searxng", "duckduckgo"]
        assert config.SEARXNG_URL is None
    finally:
        monkeypatch.undo()
        importlib.reload(config)


class FakeModel:
    """Stands in for the chat model: records the schema and prompt, returns a canned answer."""

    def __init__(self, answer):
        self.answer = answer
        self.schema = None
        self.prompt = None

    def with_structured_output(self, schema):
        self.schema = schema
        return self

    def invoke(self, prompt):
        self.prompt = prompt
        return self.answer


def test_plan_queries_asks_for_a_search_plan(monkeypatch):
    model = FakeModel(SearchPlan(queries=["a", "b"]))
    monkeypatch.setattr(llm, "get_model", lambda: model)

    assert llm.plan_queries("rust", 2) == ["a", "b"]
    assert model.schema is SearchPlan
    assert "rust" in model.prompt


def test_pick_related_topics_asks_for_related_topics(monkeypatch):
    model = FakeModel(RelatedTopics(topics=["Kubernetes", "cgroups"]))
    monkeypatch.setattr(llm, "get_model", lambda: model)

    assert llm.pick_related_topics("Docker", 2) == ["Kubernetes", "cgroups"]
    assert model.schema is RelatedTopics
    assert "Docker" in model.prompt and "exactly 2 topics" in model.prompt


def test_pick_best_puts_candidates_in_the_prompt(monkeypatch):
    model = FakeModel(Selection(picks=[]))
    monkeypatch.setattr(llm, "get_model", lambda: model)

    llm.pick_best("x", [SearchHit(url="https://x.dev", title="X docs", snippet="about x")], 5)

    assert model.schema is Selection
    assert "0. X docs | https://x.dev | about x" in model.prompt


def test_format_candidates_truncates_snippets():
    out = llm.format_candidates([SearchHit(url="u", title="t", snippet="y" * 500)])
    assert out.count("y") == 200


def test_get_model_uses_config(monkeypatch):
    monkeypatch.setattr(config, "OLLAMA_MODEL", "llama3.1:8b")
    assert llm.get_model().model == "llama3.1:8b"
