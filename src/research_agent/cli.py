"""Command line entry point: `research-agent "rust async"`."""

import argparse
import json
import logging
import sys

from rich.console import Console
from rich.logging import RichHandler

from research_agent.agents import research
from research_agent.config import settings
from research_agent.tracing import flush


def main() -> int:
    parser = argparse.ArgumentParser(description="Find good articles and docs for learning a topic.")
    parser.add_argument("topic", help="What you want to learn about")
    parser.add_argument("--model", help="Ollama model name (default: $OLLAMA_MODEL)")
    parser.add_argument("--base-url", help="Ollama base URL (default: $OLLAMA_BASE_URL)")
    parser.add_argument(
        "-n", "--max-links", type=int, default=settings.max_links, help="How many links to return"
    )
    parser.add_argument("--json", action="store_true", help="Print JSON instead of text")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    # Logs go to stderr, so --json output on stdout stays clean. The agent's own progress
    # shows by default; -v also shows what the libraries (HTTP clients and so on) log.
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(message)s",
        handlers=[RichHandler(console=Console(stderr=True), rich_tracebacks=True)],
    )
    logging.getLogger("research_agent").setLevel(logging.INFO)
    if args.model:
        settings.ollama_model = args.model
    if args.base_url:
        settings.ollama_base_url = args.base_url

    resources = research(args.topic, args.max_links)
    flush()  # send the Langfuse trace before the program ends (does nothing without Langfuse)

    if args.json:
        json.dump([resource.model_dump() for resource in resources], sys.stdout, indent=2)
        print()
        return 0
    if not resources:
        print("No results found.", file=sys.stderr)
        return 1
    for number, resource in enumerate(resources, 1):
        print(f"{number}. [{resource.kind}] {resource.title}\n   {resource.url}\n   {resource.reason}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
