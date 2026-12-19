import ssl

import httpx
import pytest

from ostra_agent.errors import gateway_failure, langfuse_connection_failure


class HttpError(Exception):
    def __init__(self, status_code):
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (HttpError(401), "gateway_auth"),
        (HttpError(403), "gateway_auth"),
        (HttpError(404), "gateway_model"),
        (HttpError(502), "gateway_unreachable"),
        (httpx.ConnectError("connection refused"), "gateway_unreachable"),
        (ssl.SSLError("CERTIFICATE_VERIFY_FAILED"), "gateway_unreachable"),
    ],
)
def test_gateway_failure_names_the_kind_of_problem(error, code):
    failure = gateway_failure(error, url="https://gateway.test", model="ollama:x")

    assert failure.code == code


def test_langfuse_connection_failure_has_a_code():
    error = httpx.ConnectError("refused")
    failure = langfuse_connection_failure(error, url="https://lf.test", action="load prompt")

    assert failure.code == "langfuse_unreachable"
