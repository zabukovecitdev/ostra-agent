from langfuse.model import TextPromptClient

from research_agent.tracing import start_langfuse

RELATED_TOPICS = "related-topics"
PLAN = "plan-queries"
RANK = "rank-results"
PROMPT_LABEL = "production"


def load_prompt(name: str) -> TextPromptClient:
    """Fetches a prompt from Langfuse, in the version labelled `production`.

    The prompts live only in Langfuse. There is no copy in the code to fall back to, so
    when Langfuse cannot be reached the run stops. Langfuse keeps a fetched prompt in memory
    for 60 seconds and fetches it again after that.

    Args:
        name: The prompt's name in Langfuse, for example `PLAN`.

    Returns:
        The prompt. `prompt.compile(topic=...)` fills in its `{{topic}}`-style variables.

    Raises:
        RuntimeError: When Langfuse cannot be reached or has no such prompt.
    """
    try:
        return start_langfuse().get_prompt(name, label=PROMPT_LABEL)
    except Exception as error:
        raise RuntimeError(f"Langfuse prompt {name!r} unavailable: {error}") from error
