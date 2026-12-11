# research-agent

A LangGraph agent that uses an Ollama model to search the web and return a short,
ranked list of URLs (docs, tutorials, articles, courses) for learning any topic.

## How it works

```
START -> plan -> search (one per query, in parallel) -> rank -> END
```

1. **plan**: the model writes a few web search queries for the topic. The plain topic is always searched too.
2. **search**: each query goes to a self-hosted [SearXNG](https://docs.searxng.org/) first. If SearXNG errors,
   is unreachable or finds nothing, the query falls back to [`ddgs`](https://pypi.org/project/ddgs/)
   (DuckDuckGo-style metasearch, no API key). See [Search](#search).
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

## HTTP API (streaming)

`research-agent-api` serves the agent over HTTP. Progress is streamed as
[Server-Sent Events](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events),
so a client sees each step as it happens and gets the links at the end.

```bash
uv run research-agent-api --host 127.0.0.1 --port 8000
curl -N "http://localhost:8000/research/stream?topic=rust+async&max_links=5"
```

`GET /research/stream` takes `topic` (required) and `max_links` (1 to 50, default `$LL_MAX_LINKS`).
Events arrive in this order:

| Event | Data |
| --- | --- |
| `status` | `{"stage": "planning"}` |
| `plan` | `{"queries": ["rust async", ...]}` |
| `status` | `{"stage": "searching"}` |
| `search` | `{"query": "...", "hits": 8, "done": 1, "total": 5}`, one per query as each finishes |
| `status` | `{"stage": "ranking"}` |
| `result` | `{"resources": [{"url", "title", "kind", "reason"}, ...]}` |
| `error` | `{"message": "..."}`, only if something failed |
| `done` | `{}`, always last |

From a browser:

```js
const es = new EventSource("/research/stream?topic=" + encodeURIComponent("vector databases"));
es.addEventListener("search", (e) => console.log("searched", JSON.parse(e.data)));
es.addEventListener("result", (e) => console.log(JSON.parse(e.data).resources));
es.addEventListener("done", () => es.close()); // otherwise EventSource reconnects
```

`GET /healthz` returns `{"status": "ok"}`. Interactive docs are at `/docs`.
The API has no authentication, so keep it on a trusted network or behind a reverse proxy.
If that proxy is nginx, the `X-Accel-Buffering: no` header the API sends already turns off buffering.

## Web app

`web/` is a small React app (Vite, Tailwind, shadcn/ui): one search field, an orb while the
agent works, each finished step as it arrives, then the list of links.

```bash
cd web
npm install
npm run dev          # http://localhost:5173, proxies /research to http://127.0.0.1:8000
API_URL=http://other-host:8000 npm run dev   # point the dev proxy elsewhere
npm run mock-api     # a fake API on port 8000 that streams canned events, for UI work
```

With Docker, `docker compose up -d web` serves the built app on http://localhost:8080
(`WEB_PORT` to change) and proxies `/research` to the `api` service, so no CORS setup is needed.
It runs nginx with the same hardening as the other services.

## Search

`research_agent.search` holds one abstract base class and two implementations:

| Class | What it does |
| --- | --- |
| `SearchProvider` | Abstract base. Subclasses implement `_search(query, max_results) -> list[SearchHit]`; the public `search()` turns any failure into `SearchError`. |
| `SearXNGProvider` | Calls `GET {SEARXNG_URL}/search?q=...&format=json` on a SearXNG instance. |
| `DuckDuckGoProvider` | Uses the `ddgs` library. |
| `SearchService` | Tries providers in order and returns the first non-empty result; `[]` if all fail. |
| `build_search_service(settings)` | Factory: builds the providers named in `SEARCH_PROVIDERS`, in that order. |

The fallback is per query: a SearXNG error or empty result only sends that query to DuckDuckGo.
Without `SEARXNG_URL` (for example a local `uv run` without Docker) SearXNG is skipped and DuckDuckGo is used.
To add a backend, subclass `SearchProvider` and register a factory in `PROVIDERS` in `search/service.py`.

With Docker, compose runs SearXNG as the `searxng` service with [`searxng/settings.yml`](searxng/settings.yml)
(JSON API on, rate limiter off). It publishes no port, so only the agent containers reach it.
It needs a secret, kept in `.env` (git-ignored):

```bash
echo "SEARXNG_SECRET=$(openssl rand -hex 32)" >> .env
```

Optionally set `SEARXNG_CONTACT_URL` (a URL or `mailto:` address) in `.env` too: SearXNG's Wikipedia,
Wikidata and OpenStreetMap engines stay off without one.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `OLLAMA_BASE_URL` | `https://ollama.example.com` | Ollama server |
| `OLLAMA_MODEL` | `qwen3.5:9b` | Model name |
| `LL_NUM_QUERIES` | `4` | Search queries the model writes |
| `LL_RESULTS_PER_QUERY` | `8` | Results fetched per query |
| `LL_MAX_LINKS` | `10` | Links returned |
| `SEARCH_PROVIDERS` | `searxng,duckduckgo` | Search backends, tried in this order |
| `SEARXNG_URL` | unset (`http://searxng:8080` in compose) | SearXNG base URL; unset skips SearXNG |
| `SEARCH_TIMEOUT` | `10` | Seconds per search request |
| `SEARXNG_SECRET` | required by compose | SearXNG `server.secret_key` |
| `API_HOST` / `API_PORT` | `127.0.0.1` / `8000` | Where `research-agent-api` listens |

## Docker

```bash
echo "SEARXNG_SECRET=$(openssl rand -hex 32)" >> .env   # once
docker compose build
docker compose up -d api                      # streaming API on http://localhost:8000 (API_PORT to change)
docker compose run --rm agent "rust async programming"
OLLAMA_MODEL=llama3.1:8b docker compose run --rm agent "kubernetes operators" -n 5 --json
```

Or without compose, with the same hardening flags:

```bash
docker build -t research-agent .
docker run --rm \
  --read-only --tmpfs /tmp:rw,noexec,nosuid,nodev,size=64m \
  --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges:true \
  -e OLLAMA_BASE_URL=https://ollama.example.com -e OLLAMA_MODEL=qwen3.5:9b \
  research-agent "rust async programming"
```

Security:

- **Non-root**: the image runs as UID/GID 10001 with no login shell. The app files are owned by root, so the agent can't change them.
- **No privilege escalation**: every setuid/setgid bit is removed from the image. Compose also drops all Linux capabilities and sets `no-new-privileges`.
- The `api`, `agent`, `web` and `searxng` services share the same hardening settings in `compose.yaml`.
  SearXNG runs as its image's own non-root user (UID 977) with `/etc/searxng` and its cache on tmpfs,
  and `settings.yml` mounted read-only.
- **Read-only filesystem**: compose mounts the root filesystem read-only, with only a small `noexec` tmpfs at `/tmp`.
  This is a runtime setting, so use `compose.yaml` or the flags above (in Kubernetes: `readOnlyRootFilesystem: true`,
  `runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `capabilities.drop: [ALL]`).

## Development

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

Tests use fake planners, rankers and search providers, so they need neither Ollama nor the network.
`build_graph(search=...)` accepts any `(query, max_results) -> list[SearchHit]` callable; by default
it builds the `SearchService` from settings.
