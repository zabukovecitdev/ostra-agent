"""Failures the CLI, the API and the prompt upload show as one line."""

import ssl
from collections.abc import Iterator
from http import HTTPStatus

# Longer error details are cut to this many characters, so the message stays on one line.
MAX_DETAIL_LENGTH = 120


class UserFacingError(RuntimeError):
    """A problem to print as one line, with a non-zero exit code and no traceback.

    The `code` names the kind of problem, for example `gateway_auth`. The web page uses it to
    show the message in the reader's language. The text stays English for the CLI and the logs.
    The codes are listed in the README, under the API's `error` event.
    """

    def __init__(self, message: str, code: str = "error") -> None:
        """Keeps the message and the code.

        Args:
            message: The one-line English message.
            code: The kind of problem, for example `langfuse_auth`.
        """
        super().__init__(message)
        self.code = code


def is_certificate_error(error: BaseException) -> bool:
    """Tells whether an error, or its cause, is a TLS certificate check failing.

    Args:
        error: The error that was raised.

    Returns:
        True when a certificate could not be verified.
    """
    for current in _chain(error):
        if isinstance(current, ssl.SSLError):
            return True
        text = str(current)
        if "CERTIFICATE_VERIFY_FAILED" in text or "certificate verify failed" in text:
            return True
    return False


def gateway_failure(error: BaseException, *, url: str, model: str) -> UserFacingError:
    """Builds the one-line message for a failed model call.

    Args:
        error: The error from the gateway client.
        url: The gateway URL from the settings.
        model: The model id from the settings.

    Returns:
        The error to show to the user.
    """
    code = "gateway_unreachable"
    if is_certificate_error(error):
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
    """Builds the one-line message for a Langfuse connection problem.

    Args:
        error: The error from the Langfuse client.
        url: The Langfuse URL from the settings.
        action: What the program was doing, for example `load prompt 'plan-queries'`.

    Returns:
        The error to show to the user.
    """
    if is_certificate_error(error):
        message = (
            f"Could not reach Langfuse at {url} to {action}: the TLS certificate could not be verified. "
            "Check LANGFUSE_BASE_URL."
        )
    else:
        reason = _short_reason(error)
        detail = f" ({reason})" if reason else ""
        message = f"Could not reach Langfuse at {url} to {action}{detail}. Check LANGFUSE_BASE_URL."
    return UserFacingError(message, "langfuse_unreachable")


def _chain(error: BaseException) -> Iterator[BaseException]:
    """Yields an error and the causes that led to it.

    Args:
        error: The error that was raised.

    Yields:
        The error, then each `__cause__`, without looping.
    """
    current: BaseException | None = error
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        yield current
        current = current.__cause__


def _status(error: BaseException) -> int | None:
    """Returns the HTTP status on the error, when it has one.

    Args:
        error: The error that was raised.

    Returns:
        The status code, or None.
    """
    for current in _chain(error):
        status = getattr(current, "status_code", None)
        if isinstance(status, int):
            return status
    return None


def _is_timeout(error: BaseException) -> bool:
    """Tells whether an error is a timed-out request.

    Args:
        error: The error that was raised.

    Returns:
        True when the request timed out.
    """
    for current in _chain(error):
        if type(current).__name__ in {"APITimeoutError", "TimeoutException", "ConnectTimeout", "ReadTimeout"}:
            return True
    return False


def _short_reason(error: BaseException) -> str:
    """Returns the root cause as one short line, without a traceback.

    Args:
        error: The error that was raised.

    Returns:
        The first line of the root cause, cut off when it is very long. Empty when there is none.
    """
    root = error
    for current in _chain(error):
        root = current
    text = str(root).strip().splitlines()[0] if str(root).strip() else ""
    if len(text) > MAX_DETAIL_LENGTH:
        return text[: MAX_DETAIL_LENGTH - 3] + "..."
    return text
