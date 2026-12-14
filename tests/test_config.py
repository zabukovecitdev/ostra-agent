import importlib

from research_agent import config


def test_config_reads_environment(monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "qwen3:8b")
    monkeypatch.setenv("LL_MAX_LINKS", "3")
    monkeypatch.setenv("SEARCH_PROVIDERS", " DuckDuckGo , searxng ")
    monkeypatch.setenv("SEARXNG_URL", "http://searxng:8080")
    monkeypatch.setenv("SEARCH_TIMEOUT", "4.5")
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    try:
        importlib.reload(config)  # read the environment again
        assert config.OLLAMA_MODEL == "qwen3:8b"
        assert config.MAX_LINKS == 3
        assert config.OLLAMA_BASE_URL == "https://ollama.example.com"
        assert config.SEARCH_PROVIDERS == ["duckduckgo", "searxng"]
        assert config.SEARXNG_URL == "http://searxng:8080"
        assert config.SEARCH_TIMEOUT == 4.5
    finally:
        monkeypatch.undo()
        importlib.reload(config)  # back to the real environment for the other tests


def test_config_defaults_search_order(monkeypatch):
    monkeypatch.setenv("SEARCH_PROVIDERS", "")
    monkeypatch.delenv("SEARXNG_URL", raising=False)
    try:
        importlib.reload(config)
        assert config.SEARCH_PROVIDERS == ["searxng", "duckduckgo"]
        assert config.SEARXNG_URL is None
    finally:
        monkeypatch.undo()
        importlib.reload(config)
