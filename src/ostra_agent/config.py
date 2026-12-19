import sys
from typing import Annotated, Literal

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
)
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

SearchProvider = Literal["searxng", "duckduckgo"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore")
    gateway_base_url: HttpUrl = Field(description="OpenAI-compatible URL of the Langfuse AI Gateway, for example https://ai-gateway.example.com/openai/v1")
    gateway_api_key: SecretStr = Field(description="Gateway key the agent sends as a Bearer token")
    gateway_model: str = Field("ollama:qwen3.5:9b", description="Model id the gateway knows, as <connection>:<model>")
    gateway_timeout: PositiveFloat = Field(120, description="Seconds to wait for one model answer from the gateway")
    num_queries: PositiveInt = Field(4, validation_alias=AliasChoices("RESEARCH_NUM_QUERIES", "LL_NUM_QUERIES"), description="Search queries the model writes")
    num_related_topics: NonNegativeInt = Field(3, validation_alias=AliasChoices("RESEARCH_NUM_RELATED_TOPICS", "LL_NUM_RELATED_TOPICS"), description="Related topics the model suggests, each searched too (0 turns this off)")
    results_per_query: PositiveInt = Field(8, validation_alias=AliasChoices("RESEARCH_RESULTS_PER_QUERY", "LL_RESULTS_PER_QUERY"), description="Results fetched per query")
    max_links: PositiveInt = Field(10, validation_alias=AliasChoices("RESEARCH_MAX_LINKS", "LL_MAX_LINKS"), description="Links returned")
    search_providers: Annotated[list[SearchProvider], NoDecode] = Field(["searxng", "duckduckgo"], description="Comma-separated search backends, tried in this order")
    searxng_url: HttpUrl | None = Field(None, description="SearXNG base URL (unset skips SearXNG)")
    search_timeout: PositiveFloat = Field(10, description="Seconds to wait for one search request")
    ostra_crawler_mcp_url: HttpUrl | None = Field(None, description="MCP endpoint of ostra-crawler, for example http://ostra-crawler:8080/mcp (unset turns page fetching off)")
    ostra_crawler_api_key: SecretStr = Field(SecretStr(""), description="ostra-crawler API key (its DASHBOARD_API_KEY), sent as X-Api-Key")
    ostra_crawler_timeout: PositiveFloat = Field(70, description="Seconds to wait for one crawler call; the crawler itself waits up to 55")
    langfuse_base_url: HttpUrl = Field(description="Your Langfuse server, for example https://langfuse.example.com")
    langfuse_public_key: str = Field(description="Langfuse project public key (pk-lf-...)")
    langfuse_secret_key: SecretStr = Field(description="Langfuse project secret key (sk-lf-...)")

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


def load_settings() -> Settings:
    """Reads the settings from the environment and from `.env`.

    Returns:
        The validated settings.

    Raises:
        SystemExit: When a value is missing or invalid. The message lists each problem.
    """
    try:
        return Settings()
    except ValidationError as error:
        sys.exit(format_errors(error))


def format_errors(error: ValidationError) -> str:
    """Writes one line per problem, named by its environment variable, with its description.

    Args:
        error: The validation error from `Settings`.

    Returns:
        The message to show on start.
    """
    accepted = _env_names()
    lines = ["Invalid configuration (set these in the environment or in .env):"]
    for problem in error.errors():
        raw = str(problem["loc"][0]).upper()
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
