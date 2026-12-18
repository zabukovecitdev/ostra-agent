import os
import subprocess
import sys

# openai uses httpx2 (a fork of httpx), so its errors take httpx2 requests.
import httpx2
import openai

from ostra_agent.cli import main
from ostra_agent.errors import UserFacingError


def test_help_without_config(tmp_path):
    env = os.environ.copy()
    for name in list(env):
        if name.startswith(("GATEWAY_", "LANGFUSE_", "LL_", "RESEARCH_", "OLLAMA_", "SEARCH_", "SEARXNG_")):
            del env[name]

    result = subprocess.run(
        [sys.executable, "-m", "ostra_agent.cli", "--help"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert "usage:" in result.stdout.lower()
    assert "topic" in result.stdout
    assert "Traceback" not in result.stderr
    assert "Invalid configuration" not in result.stderr


def test_model_failure_prints_one_line(monkeypatch, capsys):
    from ostra_agent import graph, tracing

    def fail(topic, max_links):
        raise UserFacingError(
            "Could not reach the AI gateway at https://gateway.example/openai/v1: "
            "the TLS certificate could not be verified. Check GATEWAY_BASE_URL."
        )

    monkeypatch.setattr(graph, "research", fail)
    monkeypatch.setattr(tracing, "flush", lambda: None)
    monkeypatch.setattr(sys, "argv", ["ostra-agent", "rust async"])

    assert main() == 1
    error = capsys.readouterr().err
    assert error.count("\n") == 1
    assert "Traceback" not in error
    assert "TLS certificate" in error
    assert "GATEWAY_BASE_URL" in error


def test_connection_error_from_the_gateway_prints_one_line(monkeypatch, capsys):
    from ostra_agent import graph, tracing

    def fail(topic, max_links):
        raise openai.APIConnectionError(request=httpx2.Request("POST", "https://gateway.example/openai/v1"))

    monkeypatch.setattr(graph, "research", fail)
    monkeypatch.setattr(tracing, "flush", lambda: None)
    monkeypatch.setattr(sys, "argv", ["ostra-agent", "rust"])

    assert main() == 1
    error = capsys.readouterr().err.strip()
    assert "\n" not in error
    assert "Traceback" not in error
    assert "Could not reach the AI gateway" in error
    assert "GATEWAY_BASE_URL" in error
