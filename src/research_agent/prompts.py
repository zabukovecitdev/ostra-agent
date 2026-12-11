"""The text we send to the Ollama model. Edit these to change how the agent plans and ranks.

Words in {curly braces} are filled in by llm.py with str.format().
"""

PLAN_PROMPT = """You help someone learn about a topic by finding the best material on the web.
Topic: {topic}

Write {n} distinct web search queries that together will surface:
official documentation, high quality tutorials or guides, in-depth articles,
and well regarded courses or talks. Keep each query short, like a person would type it."""

RANK_PROMPT = """You are choosing the best learning resources about: {topic}

Candidates (index. title | url | snippet):
{candidates}

Pick up to {k} candidates that are most useful for learning this topic.
Prefer official docs, reputable authors and in-depth guides.
Skip spam, SEO listicles, paywalled pages, login pages, and near duplicates.
Order them best first, and refer to each one only by its index."""
