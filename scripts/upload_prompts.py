"""Uploads the agent's starting prompts to Langfuse, labelled `production`.

Run it once on the host, after setting the LANGFUSE_* values in .env. The script is not in
the Docker image, so `docker compose run` cannot run it:

    uv run python scripts/upload_prompts.py

It skips a prompt that already exists, so the versions you edit in the Langfuse UI stay in use.
With `--force` it uploads every prompt again as a new version and moves the `production` label
to it, which replaces your edits:

    uv run python scripts/upload_prompts.py --force
"""

import ssl
import sys

import httpx
from langfuse import Langfuse
from langfuse.api import NotFoundError
from langfuse.api.core import ApiError

from ostra_agent.config import settings
from ostra_agent.errors import langfuse_connection_failure
from ostra_agent.prompts import (
    EXTRACT_NOTES_PROMPT_NAME,
    PLAN_PROMPT_NAME,
    PROMPT_LABEL,
    RANK_PROMPT_NAME,
    RELATED_TOPICS_PROMPT_NAME,
    WRITE_ANSWER_PROMPT_NAME,
)
from ostra_agent.tracing import start_langfuse

RELATED_TOPICS_TEXT = """You are a learning advisor. The learner's topic: {{topic}}

Your job is to suggest related topics that broaden their understanding — things
they may not know they should learn.

Pick topics from a mix of these angles:
- Prerequisites: foundations that make the main topic easier to understand
- Adjacent concepts: closely related ideas often used alongside it
- Alternatives: competing approaches or contrasting ideas
- Applications: where and how the topic is used in practice
- Next steps: deeper or more advanced topics to explore afterward

Rules:
- Return exactly {{k}} topics.
- Each topic is a short, specific, searchable name (2-6 words).
- Every topic must be a different subject from the learner's topic, not the same
  subject reworded. Do not reorder its words, add a generic word to it ("basics",
  "introduction", "tutorial", "guide", "fundamentals", "overview", "advanced",
  "for beginners"), or name it with a synonym or abbreviation.
- No duplicates or near-duplicates.
- Prefer specific topics over vague ones ("B-tree indexes", not "databases").
- Output only JSON matching the given schema.

Example for topic "Docker" with 5 topics:
{"topics": ["Linux namespaces and cgroups", "Container orchestration with Kubernetes",
"Virtual machines vs containers", "CI/CD pipelines", "Container image security scanning"]}

Bad topics for "Docker", because they are Docker itself reworded:
"Docker basics", "Introduction to Docker", "Docker containers", "Docker tutorial for beginners".

Bad topics for "python decorators", because they are python decorators itself reworded:
"Decorators in Python", "Python decorator functions", "Python decorators explained"."""

PLAN_TEXT = """You help someone learn about a topic by finding the best material on the web.
Topic: {{topic}}

Write {{k}} distinct web search queries that together will surface:
official documentation, high quality tutorials or guides, in-depth articles,
and well regarded courses or talks. Keep each query short, like a person would type it."""

RANK_TEXT = """You are choosing the best learning resources about: {{topic}}

Candidates (index. title | url | snippet):
{{candidates}}

Pick up to {{k}} candidates that are most useful for learning this topic.
Prefer official docs, reputable authors and in-depth guides.
Skip spam, SEO listicles, paywalled pages, login pages, and near duplicates.
Order them best first, and refer to each one only by its index."""

EXTRACT_NOTES_TEXT = """You extract short learning notes from one web page.
The learner's topic: {{topic}}
Page title: {{title}}
Page URL: {{url}}

Page Markdown (may be cut short):
{{markdown}}

Write clean notes that help someone learn this topic from this page alone.
Rules:
- summary: one or two short sentences on what the page covers.
- key_points: up to 5 important facts or ideas (empty list if none).
- steps: up to 5 practical steps the page teaches (empty list if none).
- pitfalls: up to 5 warnings or common mistakes (empty list if none).
- Prefer concrete, useful wording. Drop ads, navigation, and fluff.
- Output only JSON matching the given schema."""

WRITE_ANSWER_TEXT = """You write the final learning answer from short notes about web pages.
The learner's topic: {{topic}}

Page notes (each block starts with its source index; cite only these indexes):
{{notes}}

Choose the format:
- "guide" when the topic is a how-to or learn request (learn X, how to X, get started with X).
  Write 3 to 7 steps. Each step has title, explanation, optional try_this, and sources.
- "summary" when the topic is a short what-is or definition request.
  Write an overview of 2 to 4 sentences and no steps.

Rules:
- overview.text: short intro for a guide, or the full summary for a summary. Never leave it empty.
- overview.sources: cite at least one 1-based index from the notes above.
- Each guide step's sources: cite at least one 1-based index from the notes above.
- Only use indexes that appear in the notes. Prefer the most relevant ones.
- next_topics: a few related things to learn next (empty list if none).
- Output only JSON matching the given schema."""


def main() -> None:
    """Creates the starting prompts in Langfuse and marks them for production.

    A wrong Langfuse URL prints one line and exits with status 1. Run this on the host:
    the script is not in the Docker image.
    """
    try:
        upload("--force" in sys.argv)
    except (ApiError, httpx.HTTPError, ssl.SSLError) as error:
        print(upload_error(error), file=sys.stderr)
        sys.exit(1)


def upload(force: bool) -> None:
    """Uploads the starting prompts, skipping ones Langfuse already has.

    Args:
        force: When True, upload again and move the `production` label.
    """
    langfuse = start_langfuse()
    prompts = [
        (RELATED_TOPICS_PROMPT_NAME, RELATED_TOPICS_TEXT),
        (PLAN_PROMPT_NAME, PLAN_TEXT),
        (RANK_PROMPT_NAME, RANK_TEXT),
        (EXTRACT_NOTES_PROMPT_NAME, EXTRACT_NOTES_TEXT),
        (WRITE_ANSWER_PROMPT_NAME, WRITE_ANSWER_TEXT),
    ]
    for name, text in prompts:
        if not force and prompt_exists(langfuse, name):
            print(f"{name}: already in Langfuse, skipped (use --force to replace it)")
            continue
        prompt = langfuse.create_prompt(name=name, prompt=text, labels=[PROMPT_LABEL], type="text")
        print(f"{name}: version {prompt.version}")


def upload_error(error: BaseException) -> str:
    """Writes a Langfuse upload failure as one line.

    Args:
        error: The error from the Langfuse client.

    Returns:
        The message to print.
    """
    url = str(settings.langfuse_base_url).rstrip("/")
    if isinstance(error, (httpx.HTTPError, ssl.SSLError)):
        return str(langfuse_connection_failure(error, url=url, action="upload the prompts"))
    return f"Langfuse rejected the prompt upload: {error}"


def prompt_exists(langfuse: Langfuse, name: str) -> bool:
    """Tells if Langfuse already has a prompt with this name.

    Args:
        langfuse: The Langfuse client.
        name: The prompt's name.

    Returns:
        True when the prompt exists.
    """
    try:
        langfuse.get_prompt(name, cache_ttl_seconds=0)
    except NotFoundError:
        return False
    return True


if __name__ == "__main__":
    main()
