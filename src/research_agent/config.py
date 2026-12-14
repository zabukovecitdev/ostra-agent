"""All settings, read from environment variables once when the program starts.

Other files use them as `config.OLLAMA_MODEL`, `config.MAX_LINKS` and so on.
The CLI can change a value before running, for example `config.OLLAMA_MODEL = "llama3.1:8b"`.
"""

import os

# The Ollama server and model that plan the searches and rank the results.
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "https://ollama.example.com")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3.5:4b")

# How many search queries the model writes, how many related topics it suggests
# (each one is searched too; 0 turns this off), how many results each query fetches,
# and how many links the agent returns at the end.
NUM_QUERIES = int(os.getenv("LL_NUM_QUERIES", "4"))
NUM_RELATED_TOPICS = int(os.getenv("LL_NUM_RELATED_TOPICS", "3"))
RESULTS_PER_QUERY = int(os.getenv("LL_RESULTS_PER_QUERY", "8"))
MAX_LINKS = int(os.getenv("LL_MAX_LINKS", "10"))

# Search backends, tried in this order. The next one is used only when the
# previous one fails or finds nothing. "searxng,duckduckgo" becomes ["searxng", "duckduckgo"].
_providers = os.getenv("SEARCH_PROVIDERS") or "searxng,duckduckgo"
SEARCH_PROVIDERS = [name.strip().lower() for name in _providers.split(",") if name.strip()]

# Where SearXNG runs. When it is not set (a local run without Docker), SearXNG is skipped.
SEARXNG_URL = os.getenv("SEARXNG_URL") or None

# Seconds to wait for one search request.
SEARCH_TIMEOUT = float(os.getenv("SEARCH_TIMEOUT", "10"))

# Langfuse tracing (optional). Tracing is on only when both keys are set.
# The Langfuse library reads these same variables itself, plus LANGFUSE_BASE_URL for where to send traces.
LANGFUSE_PUBLIC_KEY = os.getenv("LANGFUSE_PUBLIC_KEY") or None
LANGFUSE_SECRET_KEY = os.getenv("LANGFUSE_SECRET_KEY") or None
