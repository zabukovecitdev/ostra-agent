from research_agent.rank import Selection, dedupe, format_candidates, normalize_url, pick_best
from research_agent.search import SearchHit


def hit(url, title="t"):
    return SearchHit(url=url, title=title, snippet="s")


def test_pick_best_puts_candidates_in_the_prompt(fake_model):
    model = fake_model(Selection(picks=[]))

    pick_best("x", [SearchHit(url="https://x.dev", title="X docs", snippet="about x")], 5)

    assert model.schema is Selection
    assert "0. X docs | https://x.dev | about x" in model.prompt


def test_format_candidates_truncates_snippets():
    out = format_candidates([SearchHit(url="u", title="t", snippet="y" * 500)])
    assert out.count("y") == 200


def test_normalize_url_ignores_scheme_www_slash_and_fragment():
    assert normalize_url("https://www.Example.com/docs/#intro") == normalize_url("http://example.com/docs")


def test_dedupe_keeps_first_occurrence():
    hits = [hit("https://a.com/x", "first"), hit("http://www.a.com/x/", "second"), hit("https://b.com")]
    assert [h.title for h in dedupe(hits)] == ["first", "t"]
