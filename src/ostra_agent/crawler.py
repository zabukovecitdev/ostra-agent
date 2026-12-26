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
    """Reads one web page as Markdown through ostra-crawler.

    If the page is not ready in time, `done` is False. Then call this function again.

    Args:
        url: The full URL of the page.

    Returns:
        The page. If the crawler cannot read it, `status` is "failed" and `error` has the cause.

    Raises:
        RuntimeError: If `OSTRA_CRAWLER_MCP_URL` is not set, or if the answer is not JSON.
        langchain_core.tools.ToolException: If the crawler refuses the request.
    """
    if not settings.ostra_crawler_mcp_url:
        raise RuntimeError("Set OSTRA_CRAWLER_MCP_URL to use ostra-crawler")
    content = _run_sync(_call_tool("fetch_page", {"url": url}))
    try:
        payload = json.loads(_text_of(content))
    except json.JSONDecodeError as error:
        raise RuntimeError("ostra-crawler returned a page that is not JSON") from error

    return Page.model_validate(payload)


async def _call_tool(name: str, arguments: dict[str, object]) -> object:
    """Calls one tool of ostra-crawler through MCP.

    Each call opens a new connection. Thus the agent can start when the crawler is not available.

    Args:
        name: The tool name, for example "fetch_page".
        arguments: The tool arguments.

    Returns:
        A string or a list of content blocks.

    Raises:
        LookupError: If the crawler has no tool with this name.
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


def _text_of(content: object) -> str:
    """Gets the text from a tool result.

    Args:
        content: A string or a list of content blocks.

    Returns:
        The text of all text blocks.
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


def _run_sync[T](coro: Coroutine[Any, Any, T]) -> T:
    """Runs an async call from sync code. A running event loop does not prevent it.

    Args:
        coro: The coroutine to run.

    Returns:
        The result of the coroutine.
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()
