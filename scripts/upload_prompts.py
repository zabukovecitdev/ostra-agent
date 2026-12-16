"""Uploads the agent's starting prompts to Langfuse, labelled `production`.

Run it once, after setting the LANGFUSE_* values in .env:

    uv run python scripts/upload_prompts.py

It skips a prompt that already exists, so the versions you edit in the Langfuse UI stay in use.
With `--force` it uploads every prompt again as a new version and moves the `production` label
to it, which replaces your edits:

    uv run python scripts/upload_prompts.py --force
"""

import sys

from langfuse.api import NotFoundError

from research_agent.prompts import PLAN, PROMPT_LABEL, RANK, RELATED_TOPICS
from research_agent.tracing import start_langfuse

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


def main() -> None:
    """Creates the three prompts in Langfuse and marks them for production."""
    force = "--force" in sys.argv
    langfuse = start_langfuse()
    for name, text in [(RELATED_TOPICS, RELATED_TOPICS_TEXT), (PLAN, PLAN_TEXT), (RANK, RANK_TEXT)]:
        if not force and prompt_exists(langfuse, name):
            print(f"{name}: already in Langfuse, skipped (use --force to replace it)")
            continue
        prompt = langfuse.create_prompt(name=name, prompt=text, labels=[PROMPT_LABEL], type="text")
        print(f"{name}: version {prompt.version}")


def prompt_exists(langfuse, name: str) -> bool:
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
