"""HTTP API that streams the agent's progress as Server-Sent Events (SSE).

    GET /research/stream?topic=rust+async&max_links=5
    GET /healthz

Run with `research-agent-api` (or `uvicorn research_agent.api:app`).

Events, in the order they arrive:

- status  {"stage": "exploring" | "planning" | "searching" | "ranking"}
- topics  {"related": [...]}  (topics the model suggests alongside the one asked for; may be empty)
- plan    {"queries": [...]}
- search  {"query": str, "hits": int, "done": int, "total": int}  (one per query, as each finishes)
- result  {"resources": [Resource, ...]}
- error   {"message": str}  (only if something failed)
- done    {}  (always last)
"""

import argparse
import json
import logging
import os

import uvicorn
from fastapi import FastAPI, Query
from fastapi.responses import StreamingResponse

from research_agent import config
from research_agent.agents import research_graph
from research_agent.tracing import run_config

log = logging.getLogger(__name__)

app = FastAPI(title="research-agent", version="0.1.0")


def sse(event: str, data: dict) -> str:
    """Format one Server-Sent Event: an `event:` line, a `data:` line and a blank line."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def research_events(topic: str, max_links: int):
    """Run the agent and yield one SSE message for each step, as soon as it finishes.

    This is a generator: every `yield` sends one message to the browser right away.
    """
    yield sse("status", {"stage": "exploring"})
    total = 0  # how many searches will run
    done = 0  # how many have finished
    try:
        # stream_mode="updates" gives us {step_name: what_the_step_returned} after every step.
        state = {"topic": topic, "max_links": max_links}
        # run_config() adds Langfuse tracing when it is set up (see tracing.py).
        for update in research_graph.stream(state, config=run_config(), stream_mode="updates"):
            for step, output in update.items():
                output = output or {}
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
    except Exception as error:  # tell the browser what went wrong instead of cutting the stream
        log.exception("research failed for %r", topic)
        yield sse("error", {"message": f"{type(error).__name__}: {error}"})
    yield sse("done", {})


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}


@app.get("/research/stream")
def research_stream(
    topic: str = Query(min_length=1, max_length=300, description="What to learn about"),
    max_links: int = Query(config.MAX_LINKS, ge=1, le=50, description="How many links to return"),
) -> StreamingResponse:
    return StreamingResponse(
        research_events(topic.strip(), max_links),
        media_type="text/event-stream",
        # Stop proxies (nginx etc.) from holding the events back.
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve the research agent over HTTP (SSE).")
    parser.add_argument("--host", default=os.getenv("API_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("API_PORT", "8000")))
    args = parser.parse_args()
    uvicorn.run(app, host=args.host, port=args.port, proxy_headers=False)


if __name__ == "__main__":
    main()
