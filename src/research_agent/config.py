"""Settings read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_OLLAMA_BASE_URL = "https://ollama.example.com"
DEFAULT_OLLAMA_MODEL = "qwen3.5:9b"


@dataclass(frozen=True)
class Settings:
    ollama_base_url: str = DEFAULT_OLLAMA_BASE_URL
    ollama_model: str = DEFAULT_OLLAMA_MODEL
    num_queries: int = 4
    results_per_query: int = 8
    max_links: int = 10

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            ollama_base_url=os.getenv("OLLAMA_BASE_URL", DEFAULT_OLLAMA_BASE_URL),
            ollama_model=os.getenv("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL),
            num_queries=int(os.getenv("LL_NUM_QUERIES", "4")),
            results_per_query=int(os.getenv("LL_RESULTS_PER_QUERY", "8")),
            max_links=int(os.getenv("LL_MAX_LINKS", "10")),
        )
