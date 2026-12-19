import argparse
import json
import logging
import sys

from rich.console import Console
from rich.logging import RichHandler


def main() -> int:
    """Runs the research agent from the command line and prints the links.

    Logs go to stderr, so the JSON output on stdout stays valid. The agent's own progress
    shows by default. The `-v` flag also shows the logs of the libraries.

    Settings are loaded after the arguments are parsed, so `--help` works without a
    configured environment. A gateway or Langfuse failure prints one line and returns 1.

    Returns:
        The exit code: 0 when the agent finds links or `--json` is set, 1 when it finds none
        or a model or connection call fails.
    """
    parser = argparse.ArgumentParser(description="Find good articles and docs for learning a topic.")
    parser.add_argument("topic", help="What you want to learn about")
    parser.add_argument("--model", help="Model id on the AI gateway (default: $GATEWAY_MODEL)")
    parser.add_argument(
        "-n",
        "--max-links",
        type=int,
        default=None,
        help="How many links to return (default: $RESEARCH_MAX_LINKS)",
    )
    parser.add_argument("--json", action="store_true", help="Print JSON instead of text")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    import ssl

    import httpx
    import openai

    from ostra_agent.config import settings
    from ostra_agent.errors import UserFacingError, gateway_failure, langfuse_connection_failure
    from ostra_agent.tracing import flush

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(message)s",
        handlers=[RichHandler(console=Console(stderr=True), rich_tracebacks=True)],
    )
    logging.getLogger("ostra_agent").setLevel(logging.INFO)
    if args.model:
        settings.gateway_model = args.model

    max_links = settings.max_links if args.max_links is None else args.max_links
    try:
        # Inside the try: importing the graph connects to Postgres when DATABASE_URL is set.
        from ostra_agent.graph import research

        resources = research(args.topic, max_links)
        flush()
    except UserFacingError as error:
        print(error, file=sys.stderr)
        return 1
    except openai.APIError as error:
        message = gateway_failure(
            error,
            url=str(settings.gateway_base_url).rstrip("/"),
            model=settings.gateway_model,
        )
        print(message, file=sys.stderr)
        return 1
    except (httpx.HTTPError, ssl.SSLError) as error:
        print(
            langfuse_connection_failure(
                error, url=str(settings.langfuse_base_url).rstrip("/"), action="finish the run"
            ),
            file=sys.stderr,
        )
        return 1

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
