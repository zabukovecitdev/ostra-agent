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

## How the code fits together

Everything is in `src/research_agent/`. Each file only imports from the ones above it in this list,
so reading them in this order works:

| File | What it holds |
| --- | --- |
| `config.py` | Validated settings (`pydantic-settings`), read from environment variables and `.env` |
| `llm.py` | The Ollama chat model, and `ask()`: send a prompt, get an answer in a pydantic shape, retry invalid output |
| `search.py` | Search step: `SearchHit`, `search_searxng()`, `search_duckduckgo()`, and `search_web()` which falls back between them |
| `prompts.py` | The prompt texts: `RELATED_TOPICS_PROMPT`, `PLAN_PROMPT`, `RANK_PROMPT` |
| `models.py` | The pydantic shapes: `Resource`, and the model's answers `RelatedTopics`, `SearchPlan`, `Selection` |
| `tracing.py` | Optional Langfuse tracing: `run_config()` for a graph run, `flush()` |
| `nodes.py` | The steps and their `State`: `expand_topics`, `plan`, `run_search`, `rank`, and the rank helpers `dedupe()` and `to_resources()` |
| `agents.py` | `build_research_agent()` wires the steps into a LangGraph graph; also the compiled `research_graph` and `research()` |
| `api.py` | The FastAPI app and the SSE stream |
| `cli.py` | The `research-agent` command |

One request, start to finish: `cli.py` calls `research()` (or `api.py` calls `research_graph.stream()`), the graph
runs `expand_topics`, then `plan`, then one `run_search` per query in parallel, then `rank`, and returns a list of `Resource`.

## Setup

```bash
uv sync
```

## Usage

```bash
export OLLAMA_BASE_URL=http://localhost:11434   # required, or set it in .env
export OLLAMA_MODEL=qwen3.5:9b          # any model on your server that supports structured output
uv run research-agent "rust async programming"
uv run research-agent "kubernetes operators" -n 5 --json
```

From Python:

```python
from research_agent.agents import research

for r in research("vector databases"):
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

`research_agent/search.py` has one function per backend and one that falls back between them:

| Function | What it does |
| --- | --- |
| `search_searxng(query, max_results)` | Calls `GET {SEARXNG_URL}/search?q=...&format=json` on a SearXNG instance. |
| `search_duckduckgo(query, max_results)` | Uses the `ddgs` library. |
| `search_web(query, max_results)` | Tries the backends named in `SEARCH_PROVIDERS`, in order, and returns the first non-empty result; `[]` if all fail. |

The fallback is per query: a SearXNG error or empty result only sends that query to DuckDuckGo.
Without `SEARXNG_URL` (for example a local `uv run` without Docker) SearXNG is skipped and DuckDuckGo is used.
To add a backend, write one more function and add it to `PROVIDERS` in `search.py`.

With Docker, compose runs SearXNG as the `searxng` service with [`searxng/settings.yml`](searxng/settings.yml)
(JSON API on, rate limiter off). It publishes no port, so only the agent containers reach it.
It needs a secret, kept in `.env` (git-ignored):

```bash
echo "SEARXNG_SECRET=$(openssl rand -hex 32)" >> .env
```

Optionally set `SEARXNG_CONTACT_URL` (a URL or `mailto:` address) in `.env` too: SearXNG's Wikipedia,
Wikidata and OpenStreetMap engines stay off without one.

## Configuration

Settings come from environment variables, then from `.env` in the working directory. They are checked on start:
a missing or invalid value stops the program with one line per problem.

| Variable | Default | Meaning |
| --- | --- | --- |
| `OLLAMA_BASE_URL` | required | Ollama server |
| `OLLAMA_MODEL` | `qwen3.5:9b` | Model name |
| `LL_NUM_QUERIES` | `4` | Search queries the model writes |
| `LL_NUM_RELATED_TOPICS` | `3` | Related topics the model suggests; each is searched too (`0` turns this off) |
| `LL_RESULTS_PER_QUERY` | `8` | Results fetched per query |
| `LL_MAX_LINKS` | `10` | Links returned |
| `SEARCH_PROVIDERS` | `searxng,duckduckgo` | Search backends, tried in this order |
| `SEARXNG_URL` | unset (`http://searxng:8080` in compose) | SearXNG base URL; unset skips SearXNG |
| `SEARCH_TIMEOUT` | `10` | Seconds per search request |
| `SEARXNG_SECRET` | required by compose | SearXNG `server.secret_key` |
| `API_HOST` / `API_PORT` | `127.0.0.1` / `8000` | Where `research-agent-api` listens |
| `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` | unset | Langfuse keys; tracing is on only when both are set |
| `LANGFUSE_BASE_URL` | Langfuse Cloud (`http://langfuse-web:3000` in compose) | Where traces are sent |

All of these can go in `.env`; [`.env.example`](.env.example) lists them.

## Tracing with Langfuse

[Langfuse](https://langfuse.com) records every run of the agent as a trace: the `plan`, `search` and
`rank` steps, and each model call with its prompt, answer, token counts and timing. It is optional:
without `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` the agent runs exactly as before and sends nothing.

How it works in the code: `tracing.run_config()` returns `{"callbacks": [CallbackHandler()]}` from
the `langfuse` package (or `{}` without keys). `research()` and the API pass it to `research_graph.invoke()` /
`research_graph.stream()` as `config=`, and LangGraph hands the handler to every step and model call in that run.
The CLI calls `tracing.flush()` before it exits so the last trace is not lost.

### Self-hosted, with Docker

[`compose.langfuse.yaml`](compose.langfuse.yaml) runs Langfuse next to the agent: the web UI, a
worker, Postgres, ClickHouse, Redis and MinIO. Only the UI publishes a port (3000); the agent reaches it
inside the compose network at `http://langfuse-web:3000`. On the first start Langfuse creates a
user, an organization and a project whose keys are your `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY`,
so there is nothing to click through.

```bash
cat >> .env <<ENV
COMPOSE_FILE=compose.yaml:compose.langfuse.yaml
LANGFUSE_PUBLIC_KEY=pk-lf-$(openssl rand -hex 16)
LANGFUSE_SECRET_KEY=sk-lf-$(openssl rand -hex 16)
LANGFUSE_INIT_USER_EMAIL=you@example.com
LANGFUSE_INIT_USER_PASSWORD=$(openssl rand -hex 12)
LANGFUSE_SALT=$(openssl rand -hex 32)
LANGFUSE_ENCRYPTION_KEY=$(openssl rand -hex 32)
LANGFUSE_NEXTAUTH_SECRET=$(openssl rand -hex 32)
LANGFUSE_POSTGRES_PASSWORD=$(openssl rand -hex 32)
LANGFUSE_CLICKHOUSE_PASSWORD=$(openssl rand -hex 32)
LANGFUSE_REDIS_PASSWORD=$(openssl rand -hex 32)
LANGFUSE_MINIO_PASSWORD=$(openssl rand -hex 32)
ENV
grep LANGFUSE_INIT_USER_PASSWORD .env        # the password to sign in with
docker compose up -d web                       # also starts the API, SearXNG and Langfuse
```

Then run a search in the web app and open http://localhost:3000 to see its trace.
`COMPOSE_FILE` in `.env` makes every `docker compose` command include the Langfuse file;
remove that line to run without it. If you open Langfuse at another address than
`http://localhost:3000`, set `LANGFUSE_URL` to it (sign-in needs it) and `LANGFUSE_PORT` to change the port.
Langfuse keeps its data in Docker volumes (`langfuse_*`); `docker compose down -v` deletes them.

The Langfuse containers come from Langfuse's own
[docker-compose.yml](https://github.com/langfuse/langfuse/blob/main/docker-compose.yml) (v4), trimmed to
what tracing needs. They run with `no-new-privileges`, and ClickHouse and MinIO as non-root users,
but not with the agent's full hardening (read-only filesystem, all capabilities dropped): Postgres
and Redis need to switch users when they start, and the Langfuse images aren't tested that way.

### Langfuse Cloud or another server

Set only the keys and the address, no `COMPOSE_FILE`:

```bash
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_BASE_URL=https://cloud.langfuse.com
```

Outside Docker, `uv run` doesn't read `.env` by itself: export the three variables, or run
`uv run --env-file .env research-agent "..."`. Against the self-hosted Langfuse, use `LANGFUSE_BASE_URL=http://localhost:3000` there.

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
  -e OLLAMA_BASE_URL=http://ollama.example:11434 -e OLLAMA_MODEL=qwen3.5:9b \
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

Tests replace the model and the web search with small fake functions using pytest's `monkeypatch`,
so they need neither Ollama nor the network.
