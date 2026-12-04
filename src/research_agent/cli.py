"""Command line entry point: `research-agent "rust async"`."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from dataclasses import replace

from research_agent.config import Settings
from research_agent.graph import find_research_agent


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Find good articles and docs for learning a topic.")
    parser.add_argument("topic", help="What you want to learn about")
    parser.add_argument("--model", help="Ollama model name (default: $OLLAMA_MODEL)")
    parser.add_argument("--base-url", help="Ollama base URL (default: $OLLAMA_BASE_URL)")
    parser.add_argument("-n", "--max-links", type=int, help="How many links to return")
    parser.add_argument("--json", action="store_true", help="Print JSON instead of text")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING)
    settings = Settings.from_env()
    overrides = {
        "ollama_model": args.model,
        "ollama_base_url": args.base_url,
        "max_links": args.max_links,
    }
    settings = replace(settings, **{k: v for k, v in overrides.items() if v is not None})

    resources = find_research_agent(args.topic, settings)
    if args.json:
        json.dump([r.model_dump() for r in resources], sys.stdout, indent=2)
        print()
    elif not resources:
        print("No results found.", file=sys.stderr)
        return 1
    else:
        for i, r in enumerate(resources, 1):
            print(f"{i}. [{r.kind}] {r.title}\n   {r.url}\n   {r.reason}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
