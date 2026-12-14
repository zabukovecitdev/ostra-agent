import pytest

from research_agent.config import Settings, load_settings


@pytest.fixture(autouse=True)
def no_env_file(monkeypatch, tmp_path):
    """Runs each test in an empty folder, so a local `.env` file cannot change the result.

    Args:
        monkeypatch: The pytest fixture that undoes the change after the test.
        tmp_path: The empty folder for the test.
    """
    monkeypatch.chdir(tmp_path)


def test_reads_environment(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama.test:11434")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen3:8b")
    monkeypatch.setenv("LL_MAX_LINKS", "3")
    monkeypatch.setenv("SEARCH_PROVIDERS", " DuckDuckGo , searxng ")
    monkeypatch.setenv("SEARXNG_URL", "http://searxng:8080")
    monkeypatch.setenv("SEARCH_TIMEOUT", "4.5")

    settings = Settings()

    assert settings.ollama_model == "qwen3:8b"
    assert settings.max_links == 3
    assert str(settings.ollama_base_url) == "http://ollama.test:11434/"
    assert settings.search_providers == ["duckduckgo", "searxng"]
    assert str(settings.searxng_url) == "http://searxng:8080/"
    assert settings.search_timeout == 4.5


def test_empty_values_use_defaults(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama.test:11434")
    monkeypatch.setenv("SEARCH_PROVIDERS", "")
    monkeypatch.setenv("SEARXNG_URL", "")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "")

    settings = Settings()

    assert settings.search_providers == ["searxng", "duckduckgo"]
    assert settings.searxng_url is None
    assert settings.langfuse_public_key is None


def test_reads_dotenv_file(monkeypatch, tmp_path):
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    (tmp_path / ".env").write_text("OLLAMA_BASE_URL=http://from-dotenv:11434\n")

    assert str(Settings().ollama_base_url) == "http://from-dotenv:11434/"


def test_stops_with_one_line_per_problem(monkeypatch):
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    monkeypatch.setenv("LL_NUM_QUERIES", "0")
    monkeypatch.setenv("SEARCH_PROVIDERS", "searxng,bing")

    with pytest.raises(SystemExit) as stop:
        load_settings()

    message = str(stop.value.code)
    assert "OLLAMA_BASE_URL: required" in message
    assert "LL_NUM_QUERIES: Input should be greater than 0 (got '0')" in message
    assert "SEARCH_PROVIDERS: Input should be 'searxng' or 'duckduckgo' (got 'bing')" in message
