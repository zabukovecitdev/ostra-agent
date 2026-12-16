import sys
from typing import Annotated, Literal

from pydantic import (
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
    num_queries: PositiveInt = Field(4, validation_alias="LL_NUM_QUERIES", description="Search queries the model writes")
    num_related_topics: NonNegativeInt = Field(3, validation_alias="LL_NUM_RELATED_TOPICS", description="Related topics the model suggests, each searched too (0 turns this off)")
    results_per_query: PositiveInt = Field(8, validation_alias="LL_RESULTS_PER_QUERY", description="Results fetched per query")
    max_links: PositiveInt = Field(10, validation_alias="LL_MAX_LINKS", description="Links returned")
    search_providers: Annotated[list[SearchProvider], NoDecode] = Field(["searxng", "duckduckgo"], description="Comma-separated search backends, tried in this order")
    searxng_url: HttpUrl | None = Field(None, description="SearXNG base URL (unset skips SearXNG)")
    search_timeout: PositiveFloat = Field(10, description="Seconds to wait for one search request")
    langfuse_base_url: HttpUrl | None = Field(None, description="Your Langfuse server, for example https://langfuse.example.com")
    langfuse_public_key: str | None = Field(None, description="Langfuse public key (tracing needs it, the secret key and the URL)")
    langfuse_secret_key: SecretStr | None = Field(None, description="Langfuse secret key (tracing needs it, the public key and the URL)")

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
    descriptions = {str(field.validation_alias or name).upper(): field.description for name, field in Settings.model_fields.items()}
    lines = ["Invalid configuration (set these in the environment or in .env):"]
    for problem in error.errors():
        name = str(problem["loc"][0]).upper()
        if problem["type"] == "missing":
            lines.append(f"  {name}: required")
        else:
            lines.append(f"  {name}: {problem['msg']} (got {problem['input']!r})")
        lines.append(f"    {descriptions[name]}")
    return "\n".join(lines)


settings = load_settings()
