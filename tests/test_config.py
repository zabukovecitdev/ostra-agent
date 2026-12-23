import pytest
from pydantic import ValidationError

from ostra_agent.config import ENVIRONMENT_CONFIGS, Settings, base, load_settings


@pytest.fixture(autouse=True)
def no_env_file(monkeypatch, tmp_path):
    """Runs each test in an empty folder, so a local `.env` file cannot change the result.

    Args:
        monkeypatch: The pytest fixture that undoes the change after the test.
        tmp_path: The empty folder for the test.
    """
    monkeypatch.chdir(tmp_path)


def test_reads_environment(monkeypatch):
    monkeypatch.setenv("GATEWAY_BASE_URL", "http://gateway.test/openai/v1")
    monkeypatch.setenv("GATEWAY_API_KEY", "secret-key")
    monkeypatch.setenv("GATEWAY_MODEL", "ollama:qwen3:8b")
    monkeypatch.setenv("LANGFUSE_BASE_URL", "https://langfuse.test")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-test")
    monkeypatch.setenv("RESEARCH_MAX_LINKS", "3")
    monkeypatch.setenv("SEARCH_PROVIDERS", " DuckDuckGo , searxng ")
    monkeypatch.setenv("SEARXNG_URL", "http://searxng:8080")
    monkeypatch.setenv("SEARCH_TIMEOUT", "4.5")

    settings = Settings()

    assert settings.gateway_model == "ollama:qwen3:8b"
    assert settings.max_links == 3
    assert str(settings.gateway_base_url) == "http://gateway.test/openai/v1"
    assert settings.gateway_api_key.get_secret_value() == "secret-key"
    assert "secret-key" not in repr(settings)
    assert str(settings.langfuse_base_url) == "https://langfuse.test/"
    assert "sk-lf-test" not in repr(settings)
    assert settings.search_providers == ["duckduckgo", "searxng"]
    assert str(settings.searxng_url) == "http://searxng:8080/"
    assert settings.search_timeout == 4.5


def test_empty_values_use_defaults(monkeypatch):
    monkeypatch.setenv("SEARCH_PROVIDERS", "")
    monkeypatch.setenv("SEARXNG_URL", "")
    monkeypatch.setenv("LL_MAX_LINKS", "")
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("ENVIRONMENT", "")
    monkeypatch.setenv("USER_ID", "")

    settings = Settings()

    assert settings.search_providers == ["searxng", "duckduckgo"]
    assert settings.searxng_url is None
    assert settings.max_links == 10
    assert settings.max_sources == 5
    assert settings.max_parallel_fetches == 3
    assert settings.max_page_chars == 15000
    assert settings.gateway_model == "ollama:qwen3.5:9b"
    assert settings.gateway_timeout == 120
    assert settings.database_url is None
    assert settings.environment == "local"
    assert settings.user_id == "local"


def test_max_parallel_fetches_cannot_exceed_crawler_limit(monkeypatch):
    monkeypatch.setenv("RESEARCH_MAX_PARALLEL_FETCHES", "6")

    with pytest.raises(ValidationError, match="less than or equal to 5"):
        Settings()


def test_deprecated_ll_names_still_work(monkeypatch):
    monkeypatch.setenv("LL_NUM_QUERIES", "2")
    monkeypatch.setenv("LL_NUM_RELATED_TOPICS", "1")
    monkeypatch.setenv("LL_RESULTS_PER_QUERY", "5")
    monkeypatch.setenv("LL_MAX_LINKS", "7")

    settings = Settings()

    assert settings.num_queries == 2
    assert settings.num_related_topics == 1
    assert settings.results_per_query == 5
    assert settings.max_links == 7

    monkeypatch.setenv("RESEARCH_MAX_LINKS", "9")
    assert Settings().max_links == 9


def test_reads_dotenv_file(monkeypatch, tmp_path):
    monkeypatch.delenv("GATEWAY_BASE_URL", raising=False)
    (tmp_path / ".env").write_text("GATEWAY_BASE_URL=http://from-dotenv/openai/v1\n")

    assert str(Settings().gateway_base_url) == "http://from-dotenv/openai/v1"


def test_environment_config_replaces_the_shared_value(monkeypatch):
    monkeypatch.setitem(ENVIRONMENT_CONFIGS, "local", {"max_links": 5, "gateway_timeout": 60})
    monkeypatch.setitem(ENVIRONMENT_CONFIGS, "prod", {"max_links": 20})
    monkeypatch.setenv("ENVIRONMENT", " Local ")

    settings = Settings()

    assert settings.max_links == 5
    assert settings.gateway_timeout == 60


def test_prod_uses_its_own_config(monkeypatch):
    monkeypatch.setitem(ENVIRONMENT_CONFIGS, "prod", {"max_links": 0})
    monkeypatch.setenv("ENVIRONMENT", "prod")

    with pytest.raises(ValidationError, match="greater than 0"):
        Settings()


@pytest.mark.parametrize("name", ["RESEARCH_MAX_LINKS", "LL_MAX_LINKS"])
def test_environment_variable_replaces_the_environment_config(monkeypatch, name):
    monkeypatch.setitem(ENVIRONMENT_CONFIGS, "local", {"max_links": 5})
    monkeypatch.setenv(name, "3")

    assert Settings().max_links == 3


def test_dotenv_selects_the_environment(monkeypatch, tmp_path):
    monkeypatch.delenv("ENVIRONMENT")
    monkeypatch.setitem(ENVIRONMENT_CONFIGS, "prod", {"max_links": 0})
    (tmp_path / ".env").write_text("ENVIRONMENT=prod\n")

    with pytest.raises(ValidationError, match="greater than 0"):
        Settings()


@pytest.mark.parametrize("config", [base.CONFIG, *ENVIRONMENT_CONFIGS.values()])
def test_config_files_contain_only_known_settings(config):
    assert config.keys() <= Settings.model_fields.keys()


def test_stops_with_one_line_per_problem(monkeypatch):
    monkeypatch.delenv("GATEWAY_BASE_URL", raising=False)
    monkeypatch.delenv("GATEWAY_API_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    monkeypatch.setenv("RESEARCH_NUM_QUERIES", "0")
    monkeypatch.setenv("SEARCH_PROVIDERS", "searxng,bing")

    with pytest.raises(SystemExit) as stop:
        load_settings()

    message = str(stop.value.code)
    assert "GATEWAY_BASE_URL: required" in message
    assert "GATEWAY_API_KEY: required" in message
    assert "LANGFUSE_SECRET_KEY: required" in message
    assert "RESEARCH_NUM_QUERIES: Input should be greater than 0 (got '0')" in message
    assert "SEARCH_PROVIDERS: Input should be 'searxng' or 'duckduckgo' (got 'bing')" in message


def test_default_environment_allows_user_id_fallback(monkeypatch):
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    monkeypatch.delenv("USER_ID", raising=False)

    settings = Settings()

    assert settings.environment == "local"
    assert settings.user_id == "local"


def test_explicit_local_environment_allows_user_id_fallback(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "local")
    monkeypatch.delenv("USER_ID", raising=False)

    settings = Settings()

    assert settings.environment == "local"
    assert settings.user_id == "local"


def test_local_environment_keeps_an_explicit_user_id(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "local")
    monkeypatch.setenv("USER_ID", "alice")

    settings = Settings()

    assert settings.environment == "local"
    assert settings.user_id == "alice"


@pytest.mark.parametrize("raw", [" LOCAL ", "Local", "local"])
def test_environment_name_is_stripped_and_lowercased(monkeypatch, raw):
    monkeypatch.setenv("ENVIRONMENT", raw)
    monkeypatch.delenv("USER_ID", raising=False)

    settings = Settings()

    assert settings.environment == "local"
    assert settings.user_id == "local"


def test_whitespace_only_environment_uses_the_local_default(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "   ")
    monkeypatch.delenv("USER_ID", raising=False)

    settings = Settings()

    assert settings.environment == "local"
    assert settings.user_id == "local"


@pytest.mark.parametrize("environment", ["production", "staging", " Production ", "STAGING"])
def test_non_local_environment_requires_authentication(monkeypatch, environment):
    monkeypatch.setenv("ENVIRONMENT", environment)
    monkeypatch.delenv("USER_ID", raising=False)
    expected = environment.strip().lower()

    with pytest.raises(ValidationError, match=f"Configure authentication for environment '{expected}'"):
        Settings()


@pytest.mark.parametrize("environment", ["production", "staging"])
def test_non_local_environment_rejects_an_explicit_user_id(monkeypatch, environment):
    monkeypatch.setenv("ENVIRONMENT", environment)
    monkeypatch.setenv("USER_ID", "alice")

    with pytest.raises(ValidationError, match=f"Configure authentication for environment '{environment}'"):
        Settings()


def test_load_settings_stops_outside_local(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")

    with pytest.raises(SystemExit) as stop:
        load_settings()

    assert stop.value.code == "Configure authentication for environment 'production'"
