import sys
from typing import Annotated, Literal

from pydantic import Field, HttpUrl, NonNegativeInt, PositiveFloat, PositiveInt, ValidationError, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

SearchProvider = Literal["searxng", "duckduckgo"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore")
    ollama_base_url: HttpUrl = Field(description="Ollama server URL")
    ollama_model: str = Field("qwen3.5:4b", description="Ollama model name")
    num_queries: PositiveInt = Field(4, validation_alias="LL_NUM_QUERIES", description="Search queries the model writes")
    num_related_topics: NonNegativeInt = Field(3, validation_alias="LL_NUM_RELATED_TOPICS", description="Related topics the model suggests, each searched too (0 turns this off)")
    results_per_query: PositiveInt = Field(8, validation_alias="LL_RESULTS_PER_QUERY", description="Results fetched per query")
    max_links: PositiveInt = Field(10, validation_alias="LL_MAX_LINKS", description="Links returned")
    search_providers: Annotated[list[SearchProvider], NoDecode] = Field(["searxng", "duckduckgo"], description="Comma-separated search backends, tried in this order")
    searxng_url: HttpUrl | None = Field(None, description="SearXNG base URL (unset skips SearXNG)")
    search_timeout: PositiveFloat = Field(10, description="Seconds to wait for one search request")
    langfuse_public_key: str | None = Field(None, description="Langfuse public key (tracing needs both)")
    langfuse_secret_key: str | None = Field(None, description="Langfuse secret key (tracing needs both)")

    @field_validator("search_providers", mode="before")
    @classmethod
    def split_comma_list(cls, value: object) -> object:
        if isinstance(value, str):
            return [name.strip().lower() for name in value.split(",") if name.strip()]
        return value


def load_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as error:
        sys.exit(format_errors(error))


def format_errors(error: ValidationError) -> str:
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
