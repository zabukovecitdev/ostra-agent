import ssl

import httpx
from langfuse.api.core import ApiError
from langfuse.model import TextPromptClient

from research_agent.config import settings
from research_agent.errors import UserFacingError, langfuse_connection_failure
from research_agent.tracing import start_langfuse

RELATED_TOPICS_PROMPT_NAME = "related-topics"
PLAN_PROMPT_NAME = "plan-queries"
RANK_PROMPT_NAME = "rank-results"
PROMPT_LABEL = "production"
FETCH_TIMEOUT_SECONDS = 5
FETCH_RETRIES = 1


def load_prompt(name: str) -> TextPromptClient:
    """Fetches a prompt from Langfuse, in the version labelled `production`.

    The prompts live only in Langfuse. There is no copy in the code to fall back to, so
    when Langfuse cannot be reached the run stops. A fetch waits at most `FETCH_TIMEOUT_SECONDS`
    and is tried `FETCH_RETRIES` more time. Langfuse keeps a fetched prompt in memory for
    60 seconds and fetches it again after that.

    Args:
        name: The prompt's name in Langfuse, for example `PLAN_PROMPT_NAME`.

    Returns:
        The prompt. `prompt.compile(topic=...)` fills in its `{{topic}}`-style variables.

    Raises:
        UserFacingError: When Langfuse cannot be reached or has no such prompt.
    """
    try:
        return start_langfuse().get_prompt(
            name, label=PROMPT_LABEL, fetch_timeout_seconds=FETCH_TIMEOUT_SECONDS, max_retries=FETCH_RETRIES
        )
    except (httpx.HTTPError, ssl.SSLError) as error:
        raise langfuse_connection_failure(
            error,
            url=str(settings.langfuse_base_url).rstrip("/"),
            action=f"load prompt {name!r}",
        ) from error
    except ApiError as error:
        raise UserFacingError(f"Langfuse prompt {name!r} unavailable: {error}") from error
