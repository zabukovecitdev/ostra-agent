import ssl
from collections.abc import Iterator
from http import HTTPStatus

import httpx
import openai

from ostra_agent.config import settings

MAX_DETAIL_LENGTH = 120


class UserFacingError(RuntimeError):
    """A problem to show to the user as one line, without a traceback.

    The README lists the codes. The web page uses the code to show the message in the language
    of the user.
    """

    def __init__(self, message: str, code: str = "error") -> None:
        """Keeps the message and the code.

        Args:
            message: The message in English, in one line.
            code: The type of the problem, for example `langfuse_auth`.
        """
        super().__init__(message)
        self.code = code


def to_user_facing_error(error: Exception) -> UserFacingError | None:
    """Changes a known error into an error that the user can read.

    Args:
        error: The error that stopped the run.

    Returns:
        The error to show. None if the error is unknown.
    """
    if isinstance(error, UserFacingError):
        return error
    if isinstance(error, openai.APIError):
        url = str(settings.gateway_base_url).rstrip("/")

        return gateway_failure(error, url=url, model=settings.gateway_model)
    if isinstance(error, httpx.HTTPError | ssl.SSLError):
        url = str(settings.langfuse_base_url).rstrip("/")

        return langfuse_connection_failure(error, url=url, action="finish the run")

    return None


def gateway_failure(error: BaseException, *, url: str, model: str) -> UserFacingError:
    """Makes the error for a failed model call.

    Args:
        error: The error from the gateway client.
        url: The gateway URL from the settings.
        model: The model id from the settings.

    Returns:
        The error to show to the user.
    """
    code = "gateway_unreachable"
    if _is_certificate_error(error):
        message = (
            f"Could not reach the AI gateway at {url}: the TLS certificate could not be verified. "
            "Check GATEWAY_BASE_URL."
        )
    elif _is_timeout(error):
        message = f"The AI gateway at {url} timed out. Check GATEWAY_BASE_URL and GATEWAY_TIMEOUT."
    elif _status(error) in (HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN):
        message = "The AI gateway rejected the API key. Check GATEWAY_API_KEY."
        code = "gateway_auth"
    elif _status(error) == HTTPStatus.NOT_FOUND:
        message = f"The AI gateway does not have model {model!r}. Check GATEWAY_MODEL and GATEWAY_BASE_URL."
        code = "gateway_model"
    elif _status(error) is not None:
        status = _status(error)
        message = f"The AI gateway at {url} returned HTTP {status}. Check GATEWAY_BASE_URL and GATEWAY_MODEL."
    else:
        reason = _short_reason(error)
        detail = f" ({reason})" if reason else ""
        message = f"Could not reach the AI gateway at {url}{detail}. Check GATEWAY_BASE_URL."

    return UserFacingError(message, code)


def langfuse_connection_failure(error: BaseException, *, url: str, action: str) -> UserFacingError:
    """Makes the error for a failed Langfuse connection.

    Args:
        error: The error from the Langfuse client.
        url: The Langfuse URL from the settings.
        action: The task that failed, for example `load prompt 'plan-queries'`.

    Returns:
        The error to show to the user.
    """
    if _is_certificate_error(error):
        message = (
            f"Could not reach Langfuse at {url} to {action}: the TLS certificate could not be verified. "
            "Check LANGFUSE_BASE_URL."
        )
    else:
        reason = _short_reason(error)
        detail = f" ({reason})" if reason else ""
        message = f"Could not reach Langfuse at {url} to {action}{detail}. Check LANGFUSE_BASE_URL."

    return UserFacingError(message, "langfuse_unreachable")


def _is_certificate_error(error: BaseException) -> bool:
    """Tells if the cause of an error is an incorrect TLS certificate.

    Args:
        error: The error that was raised.

    Returns:
        True if the certificate check failed.
    """
    for current in _chain(error):
        if isinstance(current, ssl.SSLError):
            return True
        text = str(current)
        if "CERTIFICATE_VERIFY_FAILED" in text or "certificate verify failed" in text:
            return True

    return False


def _chain(error: BaseException) -> Iterator[BaseException]:
    """Gives an error and each of its causes.

    Args:
        error: The error that was raised.

    Yields:
        The error, then each `__cause__`. Each error occurs one time.
    """
    current: BaseException | None = error
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        yield current
        current = current.__cause__


def _status(error: BaseException) -> int | None:
    """Finds the HTTP status of an error.

    Args:
        error: The error that was raised.

    Returns:
        The status code. None if there is no status.
    """
    for current in _chain(error):
        status = getattr(current, "status_code", None)
        if isinstance(status, int):
            return status

    return None


def _is_timeout(error: BaseException) -> bool:
    """Tells if the cause of an error is a timeout.

    Args:
        error: The error that was raised.

    Returns:
        True if the request timed out.
    """
    for current in _chain(error):
        if type(current).__name__ in {"APITimeoutError", "TimeoutException", "ConnectTimeout", "ReadTimeout"}:
            return True

    return False


def _short_reason(error: BaseException) -> str:
    """Writes the root cause of an error as one short line.

    Args:
        error: The error that was raised.

    Returns:
        The first line of the root cause, with a maximum of `MAX_DETAIL_LENGTH` characters.
    """
    root = error
    for current in _chain(error):
        root = current
    text = str(root).strip().splitlines()[0] if str(root).strip() else ""
    if len(text) > MAX_DETAIL_LENGTH:
        return text[: MAX_DETAIL_LENGTH - 3] + "..."

    return text
