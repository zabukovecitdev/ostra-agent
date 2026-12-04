# research-agent

A LangGraph agent that uses an Ollama model to search the web and return a short,
ranked list of URLs (docs, tutorials, articles, courses) for learning any topic.

## How it works

```
START -> plan -> search (one per query, in parallel) -> rank -> END
```

1. **plan**: the model writes a few web search queries for the topic. The plain topic is always searched too.
2. **search**: each query runs through [`ddgs`](https://pypi.org/project/ddgs/) (free metasearch, no API key).
3. **rank**: results are de-duplicated, then the model picks the best ones *by index*,
   so it can only return URLs that the search actually found.

## Setup

```bash
uv sync
```

## Usage

```bash
export OLLAMA_MODEL=qwen3.5:9b          # any model on your server that supports structured output
uv run research-agent "rust async programming"
uv run research-agent "kubernetes operators" -n 5 --json
```

From Python:

```python
from research_agent import find_research_agent

for r in find_research_agent("vector databases"):
    print(r.kind, r.url, r.reason)
```

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `OLLAMA_BASE_URL` | `https://ollama.example.com` | Ollama server |
| `OLLAMA_MODEL` | `qwen3.5:9b` | Model name |
| `LL_NUM_QUERIES` | `4` | Search queries the model writes |
| `LL_RESULTS_PER_QUERY` | `8` | Results fetched per query |
| `LL_MAX_LINKS` | `10` | Links returned |

## Development

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

Tests use fake planners, rankers and search functions, so they need neither Ollama nor the network.
To use a different search backend, pass any `(query, max_results) -> list[SearchHit]` function
as `search=` to `build_graph`.
