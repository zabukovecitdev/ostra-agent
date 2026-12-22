import ssl
from http import HTTPStatus

import httpx
from langfuse.api.core import ApiError
from langfuse.model import ChatPromptClient

from ostra_agent.config import settings
from ostra_agent.errors import UserFacingError, langfuse_connection_failure
from ostra_agent.tracing import start_langfuse

RELATED_TOPICS_PROMPT_NAME = "related-topics"
PLAN_PROMPT_NAME = "plan-queries"
RANK_PROMPT_NAME = "rank-results"
EXTRACT_NOTES_PROMPT_NAME = "extract-notes"
WRITE_ANSWER_PROMPT_NAME = "write-answer"
PROMPT_LABEL = "production"
FETCH_TIMEOUT_SECONDS = 5
FETCH_RETRIES = 1


def load_prompt(name: str) -> ChatPromptClient:
    """Fetches a chat prompt from Langfuse, in the version labelled `production`.

    The prompts live only in Langfuse. There is no copy in the code to fall back to, so
    when Langfuse cannot be reached the run stops. A fetch waits at most `FETCH_TIMEOUT_SECONDS`
    and is tried `FETCH_RETRIES` more time. Langfuse keeps a fetched prompt in memory for
    60 seconds and fetches it again after that.

    Args:
        name: The prompt's name in Langfuse, for example `PLAN_PROMPT_NAME`.

    Returns:
        The chat prompt. `prompt.compile(topic=...)` fills in its `{{topic}}`-style variables
        and returns a list of `system` and `user` messages.

    Raises:
        UserFacingError: When Langfuse cannot be reached, has no such prompt, or the prompt
            is not `type="chat"`.
    """
    try:
        prompt = start_langfuse().get_prompt(
            name,
            label=PROMPT_LABEL,
            type="chat",
            fetch_timeout_seconds=FETCH_TIMEOUT_SECONDS,
            max_retries=FETCH_RETRIES,
        )
    except (httpx.HTTPError, ssl.SSLError) as error:
        raise langfuse_connection_failure(
            error,
            url=str(settings.langfuse_base_url).rstrip("/"),
            action=f"load prompt {name!r}",
        ) from error
    except ApiError as error:
        raise langfuse_api_failure(error, name) from error
    if not isinstance(prompt, ChatPromptClient):
        raise UserFacingError(
            f"Langfuse prompt {name!r} labelled {PROMPT_LABEL!r} is not type='chat'. "
            "Delete the existing text prompt in the Langfuse UI, then run scripts/upload_prompts.py.",
            "langfuse_prompt_type",
        )
    return prompt


def langfuse_api_failure(error: ApiError, name: str) -> UserFacingError:
    """Builds the one-line message for a prompt that Langfuse refused to send.

    Args:
        error: The error from the Langfuse client. Its `status_code` tells what went wrong.
        name: The prompt's name in Langfuse.

    Returns:
        The error to show to the user, without the raw answer from Langfuse.
    """
    status = error.status_code
    if status in (HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN):
        return UserFacingError(
            "Langfuse rejected the API keys. Check LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY.",
            "langfuse_auth",
        )
    if status == HTTPStatus.NOT_FOUND:
        return UserFacingError(
            f"Langfuse has no prompt {name!r} labelled {PROMPT_LABEL!r}. Run scripts/upload_prompts.py.",
            "langfuse_prompt_missing",
        )
    status_text = f"HTTP {status}" if isinstance(status, int) else "an error"
    return UserFacingError(
        f"Langfuse could not send prompt {name!r} ({status_text}). Check LANGFUSE_BASE_URL.",
        "langfuse_error",
    )
