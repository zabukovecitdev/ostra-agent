"""HTTP API: stream research progress as Server-Sent Events.

    GET /research/stream?topic=rust+async&max_links=5
    GET /healthz

Run with ``research-agent-api`` (or ``uvicorn research_agent.api:app``).
"""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import AsyncIterator, Callable
from dataclasses import replace
from typing import Annotated, Any

from fastapi import FastAPI, Query
from fastapi.responses import StreamingResponse

from research_agent.config import Settings
from research_agent.graph import build_ollama_graph
from research_agent.stream import stream_research

GraphFactory = Callable[[Settings], Any]


def format_sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def create_app(graph_factory: GraphFactory = build_ollama_graph, settings: Settings | None = None) -> FastAPI:
    base_settings = settings or Settings.from_env()
    app = FastAPI(title="research-agent", version="0.1.0")

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/research/stream")
    async def research_stream(
        topic: Annotated[str, Query(min_length=1, max_length=300, description="What to learn about")],
        max_links: Annotated[int | None, Query(ge=1, le=50, description="How many links to return")] = None,
    ) -> StreamingResponse:
        run_settings = base_settings if max_links is None else replace(base_settings, max_links=max_links)
        graph = graph_factory(run_settings)

        async def events() -> AsyncIterator[str]:
            async for event, data in stream_research(graph, topic.strip()):
                yield format_sse(event, data)
            yield format_sse("done", {})

        return StreamingResponse(
            events(),
            media_type="text/event-stream",
            # Stop proxies (nginx etc.) from buffering the stream.
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return app


def __getattr__(name: str) -> FastAPI:
    # `uvicorn research_agent.api:app` builds the app lazily, so importing this module reads no env vars.
    if name == "app":
        return create_app()
    raise AttributeError(name)


def main(argv: list[str] | None = None) -> int:
    import uvicorn

    parser = argparse.ArgumentParser(description="Serve the research agent over HTTP (SSE).")
    parser.add_argument("--host", default=os.getenv("API_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("API_PORT", "8000")))
    args = parser.parse_args(argv)
    uvicorn.run(create_app(), host=args.host, port=args.port, proxy_headers=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
