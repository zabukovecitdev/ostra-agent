# research-agent

A LangGraph agent that uses a model behind your Langfuse AI Gateway to search the web and return a short,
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
| `tracing.py` | Langfuse: `start_langfuse()` makes the client, `run_config()` traces a graph run, `flush()` |
| `prompts.py` | The names of the prompts in Langfuse, and `load_prompt()` which fetches one |
| `llm.py` | The chat model behind the AI gateway, `ask()`: fill a Langfuse prompt, send it, get an answer in a pydantic shape, retry invalid output, and `call_gateway()`: the circuit breaker |
| `search.py` | Search step: `SearchHit`, `search_searxng()`, `search_duckduckgo()`, and `search_web()` which falls back between them |
| `models.py` | The pydantic shapes: `Resource`, and the model's answers `RelatedTopics`, `SearchPlan`, `Selection` |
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
cp .env.example .env                    # then set the GATEWAY_* and LANGFUSE_* values in it
uv run python scripts/upload_prompts.py # once: puts the prompts into Langfuse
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
| `GATEWAY_BASE_URL` | required | OpenAI route of your Langfuse AI Gateway, ending in `/openai/v1` |
| `GATEWAY_API_KEY` | required | Gateway key, sent as a `Bearer` token |
| `GATEWAY_MODEL` | `ollama:qwen3.5:9b` | Model id on the gateway, as `<connection>:<model>` |
| `GATEWAY_TIMEOUT` | `120` | Seconds to wait for one model answer |
| `LL_NUM_QUERIES` | `4` | Search queries the model writes |
| `LL_NUM_RELATED_TOPICS` | `3` | Related topics the model suggests; each is searched too (`0` turns this off) |
| `LL_RESULTS_PER_QUERY` | `8` | Results fetched per query |
| `LL_MAX_LINKS` | `10` | Links returned |
| `SEARCH_PROVIDERS` | `searxng,duckduckgo` | Search backends, tried in this order |
| `SEARXNG_URL` | unset (`http://searxng:8080` in compose) | SearXNG base URL; unset skips SearXNG |
| `SEARCH_TIMEOUT` | `10` | Seconds per search request |
| `SEARXNG_SECRET` | required by compose | SearXNG `server.secret_key` |
| `API_HOST` / `API_PORT` | `127.0.0.1` / `8000` | Where `research-agent-api` listens |
| `LANGFUSE_BASE_URL` | required | Your Langfuse server: prompts come from it, traces go to it |
| `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` | required | Langfuse project keys |

All of these can go in `.env`; [`.env.example`](.env.example) lists them.

## The AI gateway

Every model call goes through your [Langfuse AI Gateway](https://langfuse.com/docs/gateway), using its
OpenAI-compatible API (`ChatOpenAI` from `langchain-openai`). The gateway is the only way to a model:
there is no fallback to calling Ollama directly, because that would skip the gateway's key check and logging.

Set up once in Langfuse:

1. In AI Gateway, add an OpenAI-type connection named `ollama`. Under "Show advanced settings", set
   API Base URL to your Ollama server's OpenAI route, for example `https://ollama.example.com/v1`.
   Self-hosted Langfuse blocks private addresses for connections, so you may need to allow your Ollama
   host on Langfuse web and the gateway (`LANGFUSE_LLM_CONNECTION_WHITELISTED_HOST` and related settings).
2. Create a gateway key, ideally from a service account, and put it in `GATEWAY_API_KEY`.
3. The model id is `<connection>:<model>`, so `ollama:qwen3.5:9b`.

Check it from your machine before running the agent:

```bash
curl "$GATEWAY_BASE_URL/chat/completions" \
  -H "Authorization: Bearer $GATEWAY_API_KEY" -H "Content-Type: application/json" \
  -d '{"model":"ollama:qwen3.5:9b","messages":[{"role":"user","content":"Say hi"}]}'
```

When the gateway fails:

- Each call waits at most `GATEWAY_TIMEOUT` seconds, and a call that times out, loses its connection or
  gets a 429 or 5xx answer is retried once.
- After 3 such failures in a row, a circuit breaker (`call_gateway()` in `llm.py`) stops calling the gateway
  for 30 seconds. Runs then fail at once with "AI gateway unavailable, try again in a few seconds",
  shown by the CLI and as the error event of the web API. After the pause, one call tests the gateway;
  if it fails, the pause starts again.
- A model answer that cannot be parsed is not a gateway failure: `ask()` retries it as before.

## Langfuse: prompts and tracing

The agent needs your [Langfuse](https://langfuse.com). Its prompts live there, and every run is traced there.
Create a project in your Langfuse, copy its keys from the project settings, and set in `.env`:

```bash
LANGFUSE_BASE_URL=https://langfuse.example.com
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
```

### Prompts

The agent uses three text prompts, each in the version labelled `production`:

| Name | Used by | Variables |
| --- | --- | --- |
| `related-topics` | `expand_topics` | `{{topic}}`, `{{k}}` (how many topics) |
| `plan-queries` | `plan` | `{{topic}}`, `{{k}}` (how many queries) |
| `rank-results` | `rank` | `{{topic}}`, `{{candidates}}` (the numbered search results), `{{k}}` (how many links) |

To create them, run once:

```bash
uv run python scripts/upload_prompts.py
```

It uploads the starting texts (in the script) as version 1 of each prompt, labelled `production`.
It skips a prompt that already exists in Langfuse. `--force` uploads it anyway as a new version and
moves the `production` label to it, which replaces what you edited in the UI.
From then on, edit the prompts in the Langfuse UI (Prompts), and move the `production` label to the
version the agent should use. You can also create them by hand in the UI: type "Text", the names and
variables above. If you rename or remove a variable in the UI, the agent does not notice: the
`{{name}}` text is sent to the model as it is. Keep the variable names in the table.

`ask()` in `llm.py` fetches a prompt with `load_prompt()`, fills its variables with `prompt.compile(...)`,
and puts the prompt into the model call's metadata, so each trace shows which prompt version produced it.
The prompts live only in Langfuse: there is no copy in the code to fall back to. If Langfuse can't be
reached, or a prompt is missing, the run fails with "Langfuse prompt '...' unavailable". The Langfuse
package keeps a fetched prompt for 60 seconds, and if fetching again fails it keeps using the copy it
already has.

### Tracing

Every run of the agent is a trace: the `plan`, `search` and `rank` steps, and each model call with its
prompt, answer, token counts and timing.

`tracing.run_config(run_id)` creates the Langfuse client from the settings and returns the
`CallbackHandler`, the run name `research`, and metadata with the session id and the `research-agent` tag. `research()` and the API pass it to
`research_graph.invoke()` / `research_graph.stream()` as `config=`, and LangGraph hands the handler to every step
and model call in that run. Each run's id is also its Langfuse session id, and traces are tagged `research-agent`.
The CLI calls `tracing.flush()` before it exits so the last trace is not lost.

The gateway records its own traces of the same model calls, tagged `research-agent` too. Its default "Usage"
recording mode keeps prompts and answers out of them; the agent's trace has those.

If your Langfuse or gateway uses a certificate from your own CA, the containers need it: mount a bundle with
your CA and the public roots read-only and set `SSL_CERT_FILE` to it.

## Docker

```bash
echo "SEARXNG_SECRET=$(openssl rand -hex 32)" >> .env   # once
docker compose build
docker compose up -d api                      # streaming API on http://localhost:8000 (API_PORT to change)
docker compose run --rm agent "rust async programming"
GATEWAY_MODEL=ollama:llama3.1:8b docker compose run --rm agent "kubernetes operators" -n 5 --json
```

Or without compose, with the same hardening flags:

```bash
docker build -t research-agent .
docker run --rm \
  --read-only --tmpfs /tmp:rw,noexec,nosuid,nodev,size=64m \
  --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges:true \
  -e GATEWAY_BASE_URL=https://ai-gateway.example.com/openai/v1 -e GATEWAY_API_KEY \
  -e LANGFUSE_BASE_URL=https://langfuse.example.com -e LANGFUSE_PUBLIC_KEY -e LANGFUSE_SECRET_KEY \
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
so they need neither the gateway, Langfuse nor the network.
