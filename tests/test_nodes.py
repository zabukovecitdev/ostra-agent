from research_agent.config import settings
from research_agent.models import RelatedTopics, SearchPlan, Selection
from research_agent.nodes import (
    dedupe,
    expand_topics,
    format_candidates,
    normalize_url,
    plan,
    rank,
)
from research_agent.search import SearchHit


def hit(url, title="t"):
    return SearchHit(url=url, title=title, snippet="s")


def test_expand_topics_asks_for_related_topics(fake_model, monkeypatch):
    monkeypatch.setattr(settings, "num_related_topics", 2)
    model = fake_model(RelatedTopics(topics=["Kubernetes", "cgroups"]))

    assert expand_topics({"topic": "Docker"}) == {"related_topics": ["Kubernetes", "cgroups"]}
    assert model.schema is RelatedTopics
    assert model.prompt == "related-topics\ntopic: Docker\nk: 2"


def test_plan_asks_for_a_search_plan(fake_model):
    model = fake_model(SearchPlan(queries=["a", "b"]))

    assert plan({"topic": "rust"})["queries"] == ["rust", "a", "b"]
    assert model.schema is SearchPlan
    assert model.prompt.startswith("plan-queries\ntopic: rust\n")


def test_rank_puts_candidates_in_the_prompt(fake_model):
    model = fake_model(Selection(picks=[]))

    hits = [SearchHit(url="https://x.dev", title="X docs", snippet="about x")]
    rank({"topic": "x", "max_links": 5, "hits": hits})

    assert model.schema is Selection
    assert model.prompt.startswith("rank-results\ntopic: x\n")
    assert "0. X docs | https://x.dev | about x" in model.prompt
    assert model.prompt.endswith("k: 5")


def test_format_candidates_truncates_snippets():
    out = format_candidates([SearchHit(url="u", title="t", snippet="y" * 500)])
    assert out.count("y") == 200


def test_normalize_url_ignores_scheme_www_slash_and_fragment():
    assert normalize_url("https://www.Example.com/docs/#intro") == normalize_url("http://example.com/docs")


def test_dedupe_keeps_first_occurrence():
    hits = [hit("https://a.com/x", "first"), hit("http://www.a.com/x/", "second"), hit("https://b.com")]
    assert [h.title for h in dedupe(hits)] == ["first", "t"]
