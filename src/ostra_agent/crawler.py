import asyncio
import json
from collections.abc import Coroutine
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from langchain_mcp_adapters.client import MultiServerMCPClient
from pydantic import BaseModel

from ostra_agent.config import settings

SERVER = "ostra-crawler"


class Page(BaseModel):
    """One page returned by ostra-crawler's `fetch_page` tool."""

    url: str
    done: bool = False
    status: str = ""
    error: str = ""
    markdown: str = ""
    truncated: bool = False


def fetch_page(url: str) -> Page:
    """Reads one web page as Markdown through the `fetch_page` tool of ostra-crawler.

    The crawler fetches the page, or reuses a copy from the last hour, and waits up to 30 seconds
    for it. When the page is not ready in time, `done` is False and `markdown` is empty: call again
    with the same URL to keep waiting.

    The MCP call is async. This function runs it on the current thread when no event loop is
    running, and on a worker thread when a loop is already running (for example inside FastAPI).

    Args:
        url: The absolute http or https URL of the page.

    Returns:
        The page. A page the crawler could not fetch (404, robots.txt) has `status` "failed" and
        an `error` sentence.

    Raises:
        RuntimeError: When `OSTRA_CRAWLER_MCP_URL` is not set, or the crawler answer is not JSON.
        langchain_core.tools.ToolException: When the crawler refuses the request, for example a bad URL.
    """
    if not settings.ostra_crawler_mcp_url:
        raise RuntimeError("Set OSTRA_CRAWLER_MCP_URL to use ostra-crawler")
    content = _run_sync(call_tool("fetch_page", {"url": url}))
    try:
        payload = json.loads(text_of(content))
    except json.JSONDecodeError as error:
        raise RuntimeError("ostra-crawler returned a page that is not JSON") from error
    return Page.model_validate(payload)


def _run_sync[T](coro: Coroutine[Any, Any, T]) -> T:
    """Runs an async call from sync code, even when an event loop is already running.

    Args:
        coro: The coroutine to run.

    Returns:
        The coroutine's result.
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


async def call_tool(name: str, arguments: dict[str, object]) -> object:
    """Calls one tool of ostra-crawler over MCP.

    The adapter's tools can only be called with `await`, so this is the one async function here.
    Each call opens its own connection, so the agent starts even when the crawler is down.

    Args:
        name: The tool name, for example "fetch_page".
        arguments: The tool arguments.

    Returns:
        The tool's content: a string or a list of content blocks.

    Raises:
        LookupError: When the crawler has no tool with this name.
    """
    client = MultiServerMCPClient(
        {
            SERVER: {
                "transport": "streamable_http",
                "url": str(settings.ostra_crawler_mcp_url),
                "headers": {"X-Api-Key": settings.ostra_crawler_api_key.get_secret_value()},
                "timeout": float(settings.ostra_crawler_timeout),
            }
        },
        handle_tool_errors=False,
    )
    for tool in await client.get_tools(server_name=SERVER):
        if tool.name == name:
            return await tool.ainvoke(arguments)
    raise LookupError(f"ostra-crawler has no tool named {name!r}")


def text_of(content: object) -> str:
    """Joins the text of a tool result.

    Args:
        content: A string, or a list of content blocks such as {"type": "text", "text": "..."}.

    Returns:
        The text of every text block, joined.
    """
    if isinstance(content, str):
        return content
    blocks = content if isinstance(content, list) else []
    texts = [
        str(block["text"])
        for block in blocks
        if isinstance(block, dict) and block.get("type") == "text" and "text" in block
    ]
    return "".join(texts)
