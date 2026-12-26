import sys
from typing import Annotated, Literal, Self

from pydantic import (
    AliasChoices,
    Field,
    HttpUrl,
    NonNegativeInt,
    PositiveFloat,
    PositiveInt,
    SecretStr,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from ostra_agent.config import base, local, prod

SearchProvider = Literal["searxng", "duckduckgo"]
ENVIRONMENT_CONFIGS = {"local": local.CONFIG, "prod": prod.CONFIG}


class Settings(BaseSettings):
    """The settings from environment variables, `.env` and the config files."""

    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore", validate_by_name=True)
    gateway_base_url: HttpUrl = Field(description="OpenAI-compatible URL of the Langfuse AI Gateway, for example https://ai-gateway.example.com/openai/v1")
    gateway_api_key: SecretStr = Field(description="Gateway key the agent sends as a Bearer token")
    gateway_model: str = Field("ollama:qwen3.5:9b", description="Model id the gateway knows, as <connection>:<model>")
    gateway_timeout: PositiveFloat = Field(120, description="Seconds to wait for one model answer from the gateway")
    num_queries: PositiveInt = Field(validation_alias=AliasChoices("RESEARCH_NUM_QUERIES", "LL_NUM_QUERIES"), description="Search queries the model writes")
    num_related_topics: NonNegativeInt = Field(validation_alias=AliasChoices("RESEARCH_NUM_RELATED_TOPICS", "LL_NUM_RELATED_TOPICS"), description="Related topics the model suggests, each searched too (0 turns this off)")
    results_per_query: PositiveInt = Field(validation_alias=AliasChoices("RESEARCH_RESULTS_PER_QUERY", "LL_RESULTS_PER_QUERY"), description="Results fetched per query")
    max_links: PositiveInt = Field(validation_alias=AliasChoices("RESEARCH_MAX_LINKS", "LL_MAX_LINKS"), description="Links returned")
    max_sources: PositiveInt = Field(validation_alias="RESEARCH_MAX_SOURCES", description="Top ranked pages to read through ostra-crawler after ranking")
    max_parallel_fetches: PositiveInt = Field(le=5, validation_alias="RESEARCH_MAX_PARALLEL_FETCHES", description="How many pages to fetch at once, and how many note-extraction model calls to run at once (ostra-crawler allows 5 active crawls per client)")
    max_page_chars: PositiveInt = Field(validation_alias="RESEARCH_MAX_PAGE_CHARS", description="Max Markdown characters sent to the model when extracting notes from one page")
    search_providers: Annotated[list[SearchProvider], NoDecode] = Field(["searxng", "duckduckgo"], description="Comma-separated search backends, tried in this order")
    searxng_url: HttpUrl | None = Field(None, description="SearXNG base URL (unset skips SearXNG)")
    search_timeout: PositiveFloat = Field(10, description="Seconds to wait for one search request")
    ostra_crawler_mcp_url: HttpUrl | None = Field(None, description="MCP endpoint of ostra-crawler, for example http://ostra-crawler:8080/mcp (unset turns page fetching off)")
    ostra_crawler_api_key: SecretStr = Field(SecretStr(""), description="ostra-crawler API key (its DASHBOARD_API_KEY), sent as X-Api-Key")
    ostra_crawler_timeout: PositiveFloat = Field(70, description="Seconds to wait for one crawler call; the crawler itself waits up to 55")
    langfuse_base_url: HttpUrl = Field(description="Your Langfuse server, for example https://langfuse.example.com")
    langfuse_public_key: str = Field(description="Langfuse project public key (pk-lf-...)")
    langfuse_secret_key: SecretStr = Field(description="Langfuse project secret key (sk-lf-...)")
    database_url: SecretStr | None = Field(None, description="Postgres URL for checkpoints and memories, for example postgresql://user:password@host:5432/db (unset keeps them in memory)")
    environment: str = Field("local", description="Where the app runs. Only 'local' may use the USER_ID stand-in; any other value stops start until authentication is configured")
    user_id: str = Field("local", min_length=1, description="The user whose memories the agent saves and reads. A stand-in until authentication exists")

    @model_validator(mode="before")
    @classmethod
    def add_environment_config(cls, values: dict[str, object]) -> dict[str, object]:
        """Adds the values from the config files. Environment variables and `.env` have priority.

        Args:
            values: The values from environment variables and `.env`.

        Returns:
            The values, together with the values from the config files.
        """
        environment = cls.normalize_environment(values.get("environment", "local"))

        return base.CONFIG | ENVIRONMENT_CONFIGS.get(str(environment), {}) | values

    @field_validator("search_providers", mode="before")
    @classmethod
    def split_comma_list(cls, value: object) -> object:
        """Changes a comma-separated string into a list of lowercase names.

        Args:
            value: The value, for example "searxng, DuckDuckGo".

        Returns:
            The list of names. If the value is not a string, the same value.
        """
        if isinstance(value, str):
            return [name.strip().lower() for name in value.split(",") if name.strip()]

        return value

    @field_validator("environment", mode="before")
    @classmethod
    def normalize_environment(cls, value: object) -> object:
        """Removes spaces from the environment name and changes it to lowercase.

        Args:
            value: The value, for example " Production ".

        Returns:
            The clean name, or "local" for a blank value. If the value is not a string, the same value.
        """
        if isinstance(value, str):
            return value.strip().lower() or "local"

        return value

    @model_validator(mode="after")
    def require_authentication_outside_local(self) -> Self:
        """Prevents a start outside the local environment, because there is no authentication.

        Returns:
            The settings.

        Raises:
            ValueError: If `ENVIRONMENT` is not local.
        """
        if self.environment != "local":
            raise ValueError(f"Configure authentication for environment '{self.environment}'")

        return self


def load_settings() -> Settings:
    """Reads the settings from the environment and from `.env`.

    Returns:
        The correct settings.

    Raises:
        SystemExit: If a value is missing or incorrect.
    """
    try:
        return Settings()
    except ValidationError as error:
        sys.exit(_authentication_message(error) or _format_errors(error))


def _authentication_message(error: ValidationError) -> str | None:
    """Finds the message about missing authentication in a settings error.

    Args:
        error: The validation error from `Settings`.

    Returns:
        The message. None if the error has a different cause.
    """
    for problem in error.errors():
        message = str(problem.get("msg", "")).removeprefix("Value error, ")
        if message.startswith("Configure authentication for environment "):
            return message

    return None


def _format_errors(error: ValidationError) -> str:
    """Writes the name, the problem and the description of each incorrect setting.

    Args:
        error: The validation error from `Settings`.

    Returns:
        The message to show.
    """
    accepted = _environment_names()
    lines = ["Invalid configuration (set these in the environment, in .env or in the config files):"]
    for problem in error.errors():
        loc = problem["loc"]
        raw = str(loc[0]).upper() if loc else "CONFIGURATION"
        name, description = accepted.get(raw, (raw, ""))
        if problem["type"] == "missing":
            lines.append(f"  {name}: required")
        else:
            lines.append(f"  {name}: {problem['msg']} (got {problem['input']!r})")
        lines.append(f"    {description}")

    return "\n".join(lines)


def _environment_names() -> dict[str, tuple[str, str | None]]:
    """Finds the current name and the description for each accepted environment variable.

    A setting can have old names that are still accepted. Messages show the current name.

    Returns:
        The current name and the description, for each accepted name.
    """
    accepted: dict[str, tuple[str, str | None]] = {}
    for field_name, field in Settings.model_fields.items():
        alias = field.validation_alias
        if isinstance(alias, AliasChoices):
            names = [str(choice).upper() for choice in alias.choices]
        elif alias:
            names = [str(alias).upper()]
        else:
            names = [field_name.upper()]
        canonical = names[0]
        for name in [*names, field_name.upper()]:
            accepted[name] = (canonical, field.description)

    return accepted


settings = load_settings()
