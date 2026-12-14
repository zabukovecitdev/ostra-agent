"""Topics step: ask the model for topics worth learning alongside the one the user asked about."""

from pydantic import BaseModel, Field

from research_agent.llm import ask


class RelatedTopics(BaseModel):
    """LLM output: topics related to the one the user asked about."""

    topics: list[str] = Field(description="Short, specific, searchable topic names.")


def pick_related_topics(topic: str, k: int) -> list[str]:
    """Ask the model for `k` topics worth learning alongside `topic`."""
    return ask(RelatedTopics, RELATED_TOPICS_PROMPT.format(topic=topic, k=k)).topics


RELATED_TOPICS_PROMPT = """You are a learning advisor. The learner's topic: {topic}

Your job is to suggest related topics that broaden their understanding — things
they may not know they should learn.

Pick topics from a mix of these angles:
- Prerequisites: foundations that make the main topic easier to understand
- Adjacent concepts: closely related ideas often used alongside it
- Alternatives: competing approaches or contrasting ideas
- Applications: where and how the topic is used in practice
- Next steps: deeper or more advanced topics to explore afterward

Rules:
- Return exactly {k} topics.
- Each topic is a short, specific, searchable name (2-6 words).
- Every topic must be a different subject from the learner's topic, not the same
  subject reworded. Do not reorder its words, add a generic word to it ("basics",
  "introduction", "tutorial", "guide", "fundamentals", "overview", "advanced",
  "for beginners"), or name it with a synonym or abbreviation.
- No duplicates or near-duplicates.
- Prefer specific topics over vague ones ("B-tree indexes", not "databases").
- Output only JSON matching the given schema.

Example for topic "Docker" with 5 topics:
{{"topics": ["Linux namespaces and cgroups", "Container orchestration with Kubernetes",
"Virtual machines vs containers", "CI/CD pipelines", "Container image security scanning"]}}

Bad topics for "Docker", because they are Docker itself reworded:
"Docker basics", "Introduction to Docker", "Docker containers", "Docker tutorial for beginners".

Bad topics for "python decorators", because they are python decorators itself reworded:
"Decorators in Python", "Python decorator functions", "Python decorators explained"."""
