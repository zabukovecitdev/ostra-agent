import argparse
import logging
import os
from collections.abc import Iterator
from typing import Any

import uvicorn
from fastapi import FastAPI, Query
from fastapi.sse import EventSourceResponse, ServerSentEvent

from ostra_agent.config import settings
from ostra_agent.errors import to_user_facing_error
from ostra_agent.graph import new_run_config, research_graph
from ostra_agent.nodes.reading import pages_to_fetch
from ostra_agent.nodes.state import ResearchInput

log = logging.getLogger(__name__)

app = FastAPI(title="ostra-agent", version="0.1.0")


@app.get("/research/stream", response_class=EventSourceResponse)
def research_stream(
    topic: str = Query(min_length=1, max_length=300, description="What to learn about"),
    max_links: int = Query(settings.max_links, ge=1, le=50, description="How many links to return"),
) -> Iterator[ServerSentEvent]:
    """Streams the progress of one research run. The README lists the events.

    Args:
        topic: The topic of the user.
        max_links: The maximum number of links to return.

    Yields:
        One event for each completed step. The last event is always `done`.
    """
    topic = topic.strip()
    try:
        yield from _run_events(topic, max_links)
    except Exception as error:
        yield _error_event(topic, error)
    yield ServerSentEvent(event="done", data={})


@app.get("/healthz")
def healthz() -> dict[str, str]:
    """Tells a health check that the API operates.

    Returns:
        A constant status.
    """
    return {"status": "ok"}


def main() -> None:
    """Starts the HTTP API on the host and port from the command line."""
    parser = argparse.ArgumentParser(description="Serve the research agent over HTTP (SSE).")
    parser.add_argument("--host", default=os.getenv("API_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("API_PORT", "8000")))
    args = parser.parse_args()
    uvicorn.run(app, host=args.host, port=args.port, proxy_headers=False)


def _run_events(topic: str, max_links: int) -> Iterator[ServerSentEvent]:
    """Runs the agent and gives the events of each step.

    Args:
        topic: The topic of the user.
        max_links: The maximum number of links to return.

    Yields:
        The events in the sequence of the run.
    """
    yield _status_event("exploring")
    start: ResearchInput = {"topic": topic, "max_links": max_links}
    searches = {"done": 0, "total": 0}
    for mode, payload in research_graph.stream(
        start, config=new_run_config(), stream_mode=["updates", "custom"]
    ):
        if not isinstance(payload, dict):
            continue
        if mode == "custom":
            yield from _custom_events(payload)
            continue
        for step, output in payload.items():
            yield from _step_events(step, output or {}, searches)


def _custom_events(payload: dict[str, Any]) -> Iterator[ServerSentEvent]:
    """Changes a progress message from a graph step into an event.

    Args:
        payload: The message, with the event name in `event`.

    Yields:
        One `read` event. Nothing for other messages.
    """
    if payload.get("event") == "read":
        yield ServerSentEvent(
            event="read", data={key: value for key, value in payload.items() if key != "event"}
        )


def _step_events(step: str, output: dict[str, Any], searches: dict[str, int]) -> Iterator[ServerSentEvent]:
    """Changes the output of one completed graph step into events.

    Args:
        step: The name of the step.
        output: The values that the step returned.
        searches: The number of completed searches and of all searches. This function updates it.

    Yields:
        The events for the step.
    """
    match step:
        case "expand_topics":
            yield ServerSentEvent(event="topics", data={"related": output["related_topics"]})
            yield _status_event("planning")
        case "plan":
            searches["total"] = len(output["queries"])
            yield ServerSentEvent(event="plan", data={"queries": output["queries"]})
            yield _status_event("searching")
        case "search":
            searches["done"] += 1
            result = {"query": output["searched"][0], "hits": len(output["hits"])}
            yield ServerSentEvent(event="search", data={**result, **searches})
            if searches["done"] == searches["total"]:
                yield _status_event("ranking")
        case "rank":
            yield ServerSentEvent(event="result", data={"resources": output["resources"]})
            if pages_to_fetch(output["resources"]):
                yield _status_event("reading")
        case "extract_notes" if output["page_notes"]:
            yield _status_event("writing")
        case "write_answer" if output["answer"]:
            yield ServerSentEvent(event="answer", data=output["answer"])


def _status_event(stage: str) -> ServerSentEvent:
    """Makes the event that starts a stage.

    Args:
        stage: The name of the stage.

    Returns:
        The `status` event.
    """
    return ServerSentEvent(event="status", data={"stage": stage})


def _error_event(topic: str, error: Exception) -> ServerSentEvent:
    """Changes the error of a failed run into an event.

    The details of an unknown error go only to the log.

    Args:
        topic: The topic of the user.
        error: The error that stopped the run.

    Returns:
        The `error` event, with a code and a message.
    """
    failure = to_user_facing_error(error)
    if failure is None:
        log.error("research failed for %r", topic, exc_info=error)
        message = "Unexpected error. The API log has the details."

        return ServerSentEvent(event="error", data={"code": "internal", "message": message})
    log.error("research failed for %r: %s", topic, failure)

    return ServerSentEvent(event="error", data={"code": failure.code, "message": str(failure)})


if __name__ == "__main__":
    main()
