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
    # Used until authentication exists: every run belongs to this one user. Then the user id comes from the login.
    # Allowed only when ENVIRONMENT is local, so a non-local deploy cannot start with this stand-in.
    user_id: str = Field("local", min_length=1, description="The user whose memories the agent saves and reads")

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
        """Turns a comma-separated string into a list of lowercase names.

        Args:
            value: The raw value, for example "searxng, DuckDuckGo".

        Returns:
            The list of names without blanks, or the value unchanged when it is not a string.
        """
        if isinstance(value, str):
            return [name.strip().lower() for name in value.split(",") if name.strip()]
        return value

    @field_validator("environment", mode="before")
    @classmethod
    def normalize_environment(cls, value: object) -> object:
        """Strips spaces and lowercases the environment name.

        Args:
            value: The raw value, for example " Production ".

        Returns:
            The cleaned name, "local" when the value is blank, or the value unchanged when it is not a string.
        """
        if isinstance(value, str):
            return value.strip().lower() or "local"
        return value

    @model_validator(mode="after")
    def require_authentication_outside_local(self) -> Self:
        """Stops start outside local until real authentication exists.

        The USER_ID stand-in is only for local work. A static USER_ID is not authentication,
        so a non-local environment is refused even when USER_ID is set.

        Returns:
            The settings, when the environment is local.

        Raises:
            ValueError: When ENVIRONMENT is not local.
        """
        if self.environment != "local":
            raise ValueError(f"Configure authentication for environment '{self.environment}'")
        return self


def load_settings() -> Settings:
    """Reads the settings from the environment and from `.env`.

    Returns:
        The validated settings.

    Raises:
        SystemExit: When a value is missing or invalid, or when ENVIRONMENT is not local.
    """
    try:
        return Settings()
    except ValidationError as error:
        message = authentication_guard_message(error)
        if message:
            sys.exit(message)
        sys.exit(format_errors(error))


def authentication_guard_message(error: ValidationError) -> str | None:
    """Returns the authentication-guard message from a settings error, if that is the failure.

    Args:
        error: The validation error from `Settings`.

    Returns:
        The message to show on start, or None when the error is a different problem.
    """
    for problem in error.errors():
        message = str(problem.get("msg", "")).removeprefix("Value error, ")
        if message.startswith("Configure authentication for environment "):
            return message
    return None


def format_errors(error: ValidationError) -> str:
    """Writes one line per problem, named by its environment variable, with its description.

    Args:
        error: The validation error from `Settings`.

    Returns:
        The message to show on start.
    """
    accepted = _env_names()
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


def _env_names() -> dict[str, tuple[str, str | None]]:
    """Maps every accepted environment name to the name shown in errors, and its description.

    A field may have more than one name. The first is the current one. The rest are old names
    that still work. Error messages use the current name.

    Returns:
        Each accepted name, in upper case, mapped to the current name and the field description.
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
