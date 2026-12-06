"""Run the graph and turn its progress into a stream of events.

Event types, in the order they arrive:

- ``status``  ``{"stage": "planning" | "searching" | "ranking"}``
- ``plan``    ``{"queries": [...]}``
- ``search``  ``{"query": str, "hits": int, "done": int, "total": int}`` (one per query, as each finishes)
- ``result``  ``{"resources": [Resource, ...]}``
- ``error``   ``{"message": str}`` (the stream ends after it)
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from typing import Any

log = logging.getLogger(__name__)

Event = tuple[str, dict[str, Any]]


async def stream_research(graph: Any, topic: str) -> AsyncIterator[Event]:
    """Yield ``(event_type, data)`` pairs while ``graph`` researches ``topic``."""
    yield "status", {"stage": "planning"}
    total = 0
    done = 0
    try:
        async for chunk in graph.astream({"topic": topic}, stream_mode="updates"):
            for node, update in chunk.items():
                update = update or {}
                if node == "plan":
                    queries = update.get("queries", [])
                    total = len(queries)
                    yield "plan", {"queries": queries}
                    yield "status", {"stage": "searching"}
                elif node == "search":
                    done += 1
                    query = (update.get("searched") or [""])[0]
                    yield (
                        "search",
                        {"query": query, "hits": len(update.get("hits", [])), "done": done, "total": total},
                    )
                    if done == total:
                        yield "status", {"stage": "ranking"}
                elif node == "rank":
                    resources = [r.model_dump() for r in update.get("resources", [])]
                    yield "result", {"resources": resources}
    except Exception as exc:  # report any failure to the client instead of cutting the stream
        log.exception("research failed for %r", topic)
        yield "error", {"message": f"{type(exc).__name__}: {exc}"}
