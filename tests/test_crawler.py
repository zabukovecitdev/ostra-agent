import pytest

from ostra_agent import crawler
from ostra_agent.config import settings

PAGE_JSON = '{"status": "completed", "done": true, "url": "https://example.com/", "markdown": "# Hi"}'


def test_fetch_page_reads_the_json_text_of_the_tool_result(monkeypatch):
    monkeypatch.setattr(settings, "ostra_crawler_mcp_url", "http://ostra-crawler:8080/mcp")
    seen: dict[str, object] = {}

    async def fake_call_tool(name, arguments):
        seen.update(name=name, arguments=arguments)

        return [{"type": "text", "text": PAGE_JSON}]

    monkeypatch.setattr(crawler, "_call_tool", fake_call_tool)

    page = crawler.fetch_page("https://example.com/")

    assert seen == {"name": "fetch_page", "arguments": {"url": "https://example.com/"}}
    assert page.done is True
    assert page.status == "completed"
    assert page.markdown == "# Hi"


def test_fetch_page_keeps_a_failed_crawl_as_a_normal_result(monkeypatch):
    monkeypatch.setattr(settings, "ostra_crawler_mcp_url", "http://ostra-crawler:8080/mcp")

    async def fake_call_tool(name, arguments):
        return '{"url": "https://example.com/gone", "status": "failed", "done": true, "error": "Not found."}'

    monkeypatch.setattr(crawler, "_call_tool", fake_call_tool)

    page = crawler.fetch_page("https://example.com/gone")

    assert page.status == "failed"
    assert page.error == "Not found."
    assert page.markdown == ""


def test_fetch_page_needs_the_crawler_url(monkeypatch):
    monkeypatch.setattr(settings, "ostra_crawler_mcp_url", None)

    with pytest.raises(RuntimeError, match="OSTRA_CRAWLER_MCP_URL"):
        crawler.fetch_page("https://example.com/")


def test_text_of_joins_text_blocks_and_skips_the_rest():
    blocks = [{"type": "text", "text": "a"}, {"type": "image", "base64": "x"}, {"type": "text", "text": "b"}]

    assert crawler._text_of(blocks) == "ab"
    assert crawler._text_of("plain") == "plain"
    assert crawler._text_of(None) == ""
