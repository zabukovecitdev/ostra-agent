import ddgs
from ddgs.exceptions import DDGSException

from research_agent.search import ddgs_search


class FakeDDGS:
    rows: list = []
    error: Exception | None = None

    def text(self, query, max_results):
        if self.error:
            raise self.error
        return self.rows


def test_ddgs_search_maps_rows_and_skips_missing_urls(monkeypatch):
    FakeDDGS.rows = [{"href": "https://a.com", "title": "A", "body": "about a"}, {"title": "no url"}]
    FakeDDGS.error = None
    monkeypatch.setattr(ddgs, "DDGS", FakeDDGS)

    hits = ddgs_search("q", 5)

    assert [(h.url, h.title, h.snippet, h.query) for h in hits] == [("https://a.com", "A", "about a", "q")]


def test_ddgs_search_returns_empty_on_error(monkeypatch):
    FakeDDGS.error = DDGSException("blocked")
    monkeypatch.setattr(ddgs, "DDGS", FakeDDGS)
    assert ddgs_search("q", 5) == []
