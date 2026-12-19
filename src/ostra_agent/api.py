import argparse
import json
import logging
import os
import ssl
from collections.abc import Iterator
from typing import Any

import httpx
import openai
import uvicorn
from fastapi import FastAPI, Query
from fastapi.responses import StreamingResponse

from ostra_agent.config import settings
from ostra_agent.errors import UserFacingError, gateway_failure, langfuse_connection_failure
from ostra_agent.graph import new_run_config, research_graph
from ostra_agent.nodes import ResearchInput

log = logging.getLogger(__name__)

app = FastAPI(title="ostra-agent", version="0.1.0")


@app.get("/research/stream")
def research_stream(
    topic: str = Query(min_length=1, max_length=300, description="What to learn about"),
    max_links: int = Query(settings.max_links, ge=1, le=50, description="How many links to return"),
) -> StreamingResponse:
    """Streams the progress of one research run as Server-Sent Events.

    The events arrive in this order: status, topics, status, plan, status, one search event
    per query, status, result, done. An error event replaces the rest when a step fails.
    The done event is always last. The response headers stop proxies from holding the events back.

    Args:
        topic: What the user wants to learn about.
        max_links: The maximum number of links to return.

    Returns:
        A response that sends the events as the run progresses.
    """
    return StreamingResponse(
        research_events(topic.strip(), max_links),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/healthz")
def healthz() -> dict[str, str]:
    """Tells a health check that the API runs.

    Returns:
        A fixed status object.
    """
    return {"status": "ok"}


def main() -> None:
    """Starts the HTTP API with uvicorn, on the host and port from the command line."""
    parser = argparse.ArgumentParser(description="Serve the research agent over HTTP (SSE).")
    parser.add_argument("--host", default=os.getenv("API_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("API_PORT", "8000")))
    args = parser.parse_args()
    uvicorn.run(app, host=args.host, port=args.port, proxy_headers=False)


def research_events(topic: str, max_links: int) -> Iterator[str]:
    """Runs the agent and yields one event as soon as each step finishes.

    When a step fails, the generator sends an error event, so the browser gets a message
    and the stream does not stop without one. The event carries a `code`, so the page can
    show the message in the reader's language. Gateway and Langfuse failures keep their
    own codes. An unexpected error sends only `internal` and a generic message: the
    details go to the log, not to the browser.

    Args:
        topic: What the user wants to learn about.
        max_links: The maximum number of links to return.

    Yields:
        Formatted Server-Sent Event messages.
    """
    yield sse("status", {"stage": "exploring"})
    total = 0
    done = 0
    try:
        start: ResearchInput = {"topic": topic, "max_links": max_links}
        for update in research_graph.stream(start, config=new_run_config(), stream_mode="updates"):
            for step, step_output in update.items():
                output = step_output or {}
                if step == "expand_topics":
                    yield sse("topics", {"related": output.get("related_topics", [])})
                    yield sse("status", {"stage": "planning"})
                elif step == "plan":
                    total = len(output["queries"])
                    yield sse("plan", {"queries": output["queries"]})
                    yield sse("status", {"stage": "searching"})
                elif step == "search":
                    done += 1
                    query = output["searched"][0]
                    progress = {"query": query, "hits": len(output["hits"]), "done": done, "total": total}
                    yield sse("search", progress)
                    if done == total:
                        yield sse("status", {"stage": "ranking"})
                elif step == "rank":
                    resources = [resource.model_dump() for resource in output["resources"]]
                    yield sse("result", {"resources": resources})
    except Exception as error:
        yield error_event(topic, error)
    yield sse("done", {})


def error_event(topic: str, error: BaseException) -> str:
    """Turns a failed run into one error event.

    Known gateway, Langfuse and user-facing problems keep their code and one-line
    message. Anything else is logged with a traceback and sent as `internal`, so
    the details stay in the API log.

    Args:
        topic: What the user wanted to learn about.
        error: The error that stopped the run.

    Returns:
        The formatted `error` Server-Sent Event.
    """
    if isinstance(error, UserFacingError):
        log.error("research failed for %r: %s", topic, error)
        return sse("error", {"code": error.code, "message": str(error)})
    if isinstance(error, openai.APIError):
        failure = gateway_failure(
            error,
            url=str(settings.gateway_base_url).rstrip("/"),
            model=settings.gateway_model,
        )
        log.error("research failed for %r: %s", topic, failure)
        return sse("error", {"code": failure.code, "message": str(failure)})
    if isinstance(error, (httpx.HTTPError, ssl.SSLError)):
        failure = langfuse_connection_failure(
            error,
            url=str(settings.langfuse_base_url).rstrip("/"),
            action="finish the run",
        )
        log.error("research failed for %r: %s", topic, failure)
        return sse("error", {"code": failure.code, "message": str(failure)})
    log.exception("research failed for %r", topic)
    return sse("error", {"code": "internal", "message": "Unexpected error. The API log has the details."})


def sse(event: str, data: dict[str, Any]) -> str:
    """Formats one Server-Sent Event.

    Args:
        event: The event name.
        data: The event payload, sent as JSON.

    Returns:
        An `event:` line, a `data:` line and a blank line.
    """
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


if __name__ == "__main__":
    main()
