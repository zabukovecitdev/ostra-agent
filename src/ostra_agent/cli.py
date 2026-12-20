import argparse
import json
import logging
import sys

from rich.console import Console
from rich.logging import RichHandler


def main() -> int:
    """Runs the research agent from the command line and prints the answer and links.

    When page notes exist, the guide or summary is printed first, then the ranked links.
    With `--json`, stdout is an object with `answer` and `resources`. Logs go to stderr,
    so the JSON output on stdout stays valid. The `-v` flag also shows the logs of the
    libraries.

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
        from ostra_agent.graph import research_run

        resources, answer = research_run(args.topic, max_links)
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
        payload = {
            "answer": answer.model_dump() if answer is not None else None,
            "resources": [resource.model_dump() for resource in resources],
        }
        json.dump(payload, sys.stdout, indent=2)
        print()
        return 0
    if answer is not None:
        print_answer(answer)
    if not resources:
        print("No results found.", file=sys.stderr)
        return 1
    for number, resource in enumerate(resources, 1):
        print(f"{number}. [{resource.kind}] {resource.title}\n   {resource.url}\n   {resource.reason}\n")
    return 0


def print_answer(answer: object) -> None:
    """Prints a guide or summary to stdout, before the link list.

    Args:
        answer: The cleaned Answer from the write_answer step.
    """
    from ostra_agent.models import Answer

    if not isinstance(answer, Answer):
        return
    print(answer.overview.text)
    if answer.overview.sources:
        indexes = ", ".join(str(index) for index in answer.overview.sources)
        print(f"Sources: {indexes}")
    print()
    if answer.format == "guide":
        for number, step in enumerate(answer.steps, 1):
            print(f"{number}. {step.title}")
            print(f"   {step.explanation}")
            if step.try_this:
                print(f"   Try this: {step.try_this}")
            if step.sources:
                indexes = ", ".join(str(index) for index in step.sources)
                print(f"   Sources: {indexes}")
            print()
    if answer.next_topics:
        print("Next topics: " + "; ".join(answer.next_topics))
        print()


if __name__ == "__main__":
    sys.exit(main())
