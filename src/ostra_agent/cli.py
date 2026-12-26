import argparse
import json
import logging
import sys
from typing import TYPE_CHECKING

from rich.console import Console
from rich.logging import RichHandler

if TYPE_CHECKING:
    from ostra_agent.models import Answer, Resource


def main() -> int:
    """Runs the agent from the command line and prints the answer and the links.

    The agent loads after the arguments are read. Thus `--help` operates without a configuration.

    Returns:
        The exit code. 0 if the run is successful, 1 if it fails or finds no links.
    """
    args = _parse_arguments()
    _configure_logging(args.verbose)

    from ostra_agent.config import settings
    from ostra_agent.errors import to_user_facing_error

    if args.model:
        settings.gateway_model = args.model
    max_links = settings.max_links if args.max_links is None else args.max_links
    try:
        from ostra_agent.graph import research_run
        from ostra_agent.tracing import flush

        resources, answer = research_run(args.topic, max_links)
        flush()
    except Exception as error:
        failure = to_user_facing_error(error)
        if failure is None:
            raise
        print(failure, file=sys.stderr)

        return 1

    if args.json:
        print(json.dumps([resource.model_dump() for resource in resources], indent=2))

        return 0
    if answer:
        _print_answer(answer)
    if not resources:
        print("No results found.", file=sys.stderr)

        return 1
    _print_links(resources)

    return 0


def _parse_arguments() -> argparse.Namespace:
    """Reads the arguments from the command line.

    Returns:
        The arguments.
    """
    parser = argparse.ArgumentParser(description="Find good articles and docs for learning a topic.")
    parser.add_argument("topic", help="What you want to learn about")
    parser.add_argument("--model", help="Model id on the AI gateway (default: $GATEWAY_MODEL)")
    parser.add_argument(
        "-n", "--max-links", type=int, help="How many links to return (default: $RESEARCH_MAX_LINKS)"
    )
    parser.add_argument("--json", action="store_true", help="Print a JSON array of resources")
    parser.add_argument("-v", "--verbose", action="store_true", help="Show the logs of the libraries too")

    return parser.parse_args()


def _configure_logging(verbose: bool) -> None:
    """Sends the logs to stderr. Thus stdout contains only the results.

    Args:
        verbose: True to show the logs of the libraries too.
    """
    logging.basicConfig(
        level=logging.INFO if verbose else logging.WARNING,
        format="%(message)s",
        handlers=[RichHandler(console=Console(stderr=True), rich_tracebacks=True)],
    )
    logging.getLogger("ostra_agent").setLevel(logging.INFO)


def _print_answer(answer: "Answer") -> None:
    """Prints a guide or a summary.

    Args:
        answer: The answer from the agent.
    """
    print(answer.overview.text)
    _print_sources(answer.overview.sources)
    print()
    for number, step in enumerate(answer.steps, 1):
        print(f"{number}. {step.title}\n   {step.explanation}")
        if step.try_this:
            print(f"   Try this: {step.try_this}")
        _print_sources(step.sources, indent="   ")
        print()
    if answer.next_topics:
        print(f"Next topics: {'; '.join(answer.next_topics)}\n")


def _print_sources(sources: list[int], indent: str = "") -> None:
    """Prints the source numbers in one line.

    Args:
        sources: The numbers of the links.
        indent: The text to put before the line.
    """
    print(f"{indent}Sources: {', '.join(str(source) for source in sources)}")


def _print_links(resources: "list[Resource]") -> None:
    """Prints the links as a numbered list.

    Args:
        resources: The links, with the best link first.
    """
    for number, resource in enumerate(resources, 1):
        print(f"{number}. [{resource.kind}] {resource.title}\n   {resource.url}\n   {resource.reason}\n")


if __name__ == "__main__":
    sys.exit(main())
