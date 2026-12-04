from research_agent.config import DEFAULT_OLLAMA_BASE_URL, Settings
from research_agent.llm import OllamaPlanner, OllamaRanker, format_candidates
from research_agent.models import SearchHit, SearchPlan, Selection


def test_settings_from_env(monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "qwen3:8b")
    monkeypatch.setenv("LL_MAX_LINKS", "3")
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)

    s = Settings.from_env()

    assert s.ollama_model == "qwen3:8b"
    assert s.max_links == 3
    assert s.ollama_base_url == DEFAULT_OLLAMA_BASE_URL


class FakeStructuredModel:
    """Stands in for a chat model: records the schema and prompt, returns a canned object."""

    def __init__(self, output):
        self.output = output
        self.schema = None
        self.prompt = None

    def with_structured_output(self, schema):
        self.schema = schema
        return self

    def invoke(self, prompt):
        self.prompt = prompt
        return self.output


def test_planner_asks_for_search_plan():
    model = FakeStructuredModel(SearchPlan(queries=["a", "b"]))
    assert OllamaPlanner(model)("rust", 2) == ["a", "b"]
    assert model.schema is SearchPlan
    assert "rust" in model.prompt


def test_ranker_includes_candidates_in_prompt():
    model = FakeStructuredModel(Selection(picks=[]))
    hits = [SearchHit(url="https://x.dev", title="X docs", snippet="about x")]
    OllamaRanker(model)("x", hits, 5)
    assert model.schema is Selection
    assert "0. X docs | https://x.dev | about x" in model.prompt


def test_format_candidates_truncates_snippets():
    out = format_candidates([SearchHit(url="u", title="t", snippet="y" * 500)])
    assert out.count("y") == 200
