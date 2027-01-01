# ostra-agent

A LangGraph agent that uses a model behind your Langfuse AI Gateway to search the web and return a short,
ranked list of URLs (docs, tutorials, articles, courses) for learning any topic.

## Demo

Watch the web app run a research query end to end: live progress through each agent step, a cited
step-by-step guide, and the built-in Markdown source viewer.

[![Ostra Research app workflow demo](docs/assets/ostra-agent-demo-poster.jpg)](docs/assets/ostra-agent-demo.mp4)

[Watch the demo video](docs/assets/ostra-agent-demo.mp4) (~49s)

## How it works

```mermaid
flowchart TD
    START([START]) --> expand_topics
    expand_topics --> plan
    plan --> search["search (one per query, in parallel)"]
    search --> rank
    rank --> fetch_sources
    fetch_sources --> extract_notes
    extract_notes --> write_answer
    write_answer --> remember
    remember --> END([END])
```

1. **expand_topics**: the model suggests a few related topics to learn alongside this one. Each is searched later.
   `RESEARCH_NUM_RELATED_TOPICS=0` turns this off.
2. **plan**: the model writes a few web search queries for the topic. The plain topic, and any related topics,
   are always searched too.
3. **search**: each query goes to a self-hosted [SearXNG](https://docs.searxng.org/) first. If SearXNG errors,
   is unreachable or finds nothing, the query falls back to [`ddgs`](https://pypi.org/project/ddgs/)
   (DuckDuckGo-style metasearch, no API key). See [Search](#search).
4. **rank**: results are de-duplicated, then the model picks the best ones *by index*,
   so it can only return URLs that the search actually found.
5. **fetch_sources**: when ostra-crawler is configured, the agent reads the top ranked pages as Markdown.
   Videos are skipped. When the crawler URL is unset, this step does nothing. See
   [Reading pages with ostra-crawler](#reading-pages-with-ostra-crawler).
6. **extract_notes**: for each fetched page that has text, the model writes short notes (summary, key points,
   steps, pitfalls) and selects up to three code blocks or commands by number. Thus the code is always an
   exact copy from the page. Pages that failed to load are skipped.
7. **write_answer**: when notes exist, the model writes one guide or short summary that cites those notes by
   index. Learning or how-to topics get a step-by-step guide; short what-is topics get a summary.
   Each step can show code blocks from the notes, which the model also selects by number.
8. **remember**: the run (topic, related topics, links, crawled pages and answer) is saved in a thread of the
   user in `USER_ID`. See [Threads](#threads) and [Memory](#memory).

## How the code fits together

Everything is in `src/ostra_agent/`. Each file only imports from the ones above it in this list,
so reading them in this order works:

| File | What it holds |
| --- | --- |
| `errors.py` | `UserFacingError` and the one-line messages for a gateway or Langfuse connection failure |
| `config/base.py` | The values that all environments share, for example how many links to return |
| `config/local.py`, `config/prod.py` | Only the values that are different in that environment |
| `config/__init__.py` | `Settings` (`pydantic-settings`): reads and checks the values from the files above, `.env` and environment variables |
| `memory.py` | `open_memory()`: the checkpointer and store, in Postgres when `DATABASE_URL` is set, else in memory |
| `tracing.py` | Langfuse: `start_langfuse()` makes the client, `run_config()` traces a graph run, `flush()` |
| `prompts.py` | The names of the prompts in Langfuse, and `load_prompt()` which fetches one |
| `llm.py` | The chat model behind the AI gateway, `ask()`: fill a Langfuse prompt, send it, get an answer in a pydantic shape, retry invalid output, and `call_gateway()`: the circuit breaker |
| `search.py` | Search step: `SearchHit`, `search_searxng()`, `search_duckduckgo()`, and `search_web()` which falls back between them |
| `crawler.py` | `fetch_page()`: reads one page as Markdown through ostra-crawler's MCP tool (langchain-mcp-adapters) |
| `models.py` | The pydantic shapes: `Resource`, `FetchedSource`, `NotesContent`, `PageNotes`, `Answer`, and the model's answers `RelatedTopics`, `SearchPlan`, `Selection` |
| `threads.py` | The threads of a user: list, read, save a search, delete |
| `nodes/state.py` | The values that the steps share: `ResearchInput`, `State`, `SearchTask` |
| `nodes/planning.py` | `expand_topics` and `plan` |
| `nodes/searching.py` | `send_to_search`, `run_search` and `rank` |
| `nodes/reading.py` | `fetch_sources` and `extract_notes` |
| `nodes/answering.py` | `write_answer` |
| `nodes/remembering.py` | `remember` |
| `nodes/code_blocks.py` | Finds the code blocks and commands in a page, numbers them for the prompt, and gets the ones that the model selected |
| `nodes/texts.py` | `clean_texts()`, which the steps share |
| `graph.py` | `build_research_agent()` wires the steps into a LangGraph graph; also the compiled `research_graph`, `research_run()`, and `research()` |
| `api.py` | The FastAPI app and the SSE stream |
| `cli.py` | The `ostra-agent` command |

One request, start to finish: `cli.py` calls `research_run()` (or `api.py` calls `research_graph.stream()`), the graph
runs `expand_topics`, then `plan`, then one `run_search` per query in parallel, then `rank`, then `fetch_sources`
(when ostra-crawler is configured), then `extract_notes`, then `write_answer` (a guide or short summary with
citations), then `remember`. The CLI prints the answer in text mode, then the ranked links. With `--json`,
stdout stays a JSON array of resources. The Python helper `research()` still returns only the list of `Resource`.

## Setup

```bash
uv sync
```

## Usage

```bash
cp .env.example .env                    # then set the GATEWAY_* and LANGFUSE_* values in it
uv run python scripts/upload_prompts.py # once, on the host: the script is not in the Docker image
uv run ostra-agent "rust async programming"
uv run ostra-agent "kubernetes operators" -n 5 --json
```

From Python:

```python
from ostra_agent.graph import research

for r in research("vector databases"):
    print(r.kind, r.url, r.reason)
```

### Run from an IDE

PyCharm reads the shared run configurations in `.run/`, and VS Code reads `.vscode/launch.json`. Both have
the same four entries. Do the setup above first, and run `npm install` in `web/` once.

| Entry | What it starts |
| --- | --- |
| `App` | The API and the web app together, on http://localhost:5173 |
| `API` | The HTTP API on http://localhost:8000 |
| `Web` | The web app only |
| `CLI` | The command line agent. It asks for a topic first |

VS Code needs the Python extension. PyCharm needs its JavaScript plugin for `Web` and `App`.

## HTTP API (streaming)

`ostra-agent-api` serves the agent over HTTP. Progress is streamed as
[Server-Sent Events](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events),
so a client sees each step as it happens and can show the links as soon as ranking finishes.

```bash
uv run ostra-agent-api --host 127.0.0.1 --port 8000
curl -N "http://localhost:8000/research/stream?topic=rust+async&max_links=5"
```

`GET /research/stream` takes `topic` (required), `max_links` (1 to 50, default `$RESEARCH_MAX_LINKS`) and
`thread_id` (the thread to add the search to; without it, the search starts a new [thread](#threads)).
Events arrive in this order:

| Event | Data |
| --- | --- |
| `status` | `{"stage": "exploring"}` |
| `topics` | `{"related": ["tokio", ...]}` |
| `status` | `{"stage": "planning"}` |
| `plan` | `{"queries": ["rust async", ...]}` |
| `status` | `{"stage": "searching"}` |
| `search` | `{"query": "...", "hits": 8, "done": 1, "total": 5}`, one per query as each finishes |
| `status` | `{"stage": "ranking"}` |
| `result` | `{"resources": [{"url", "title", "kind", "reason"}, ...]}` — ranked links, sent as soon as ranking finishes |
| `status` | `{"stage": "reading"}`, only when `OSTRA_CRAWLER_MCP_URL` is set and at least one non-video page is available to read |
| `read` | `{"index": 1, "url": "...", "ok": true, "done": 1, "total": 3, "markdown": "# ...", "error": ""}`, one per page as each finishes (same condition). `index` is the 1-based ranked position. `markdown` is the full crawled Markdown from ostra-crawler (not capped by `RESEARCH_MAX_PAGE_CHARS`; that limit applies only when notes are extracted for the model). On failure, `ok` is false, `markdown` is empty, and `error` holds the reason |
| `status` | `{"stage": "writing"}`, only when short notes were extracted from at least one page |
| `answer` | `{"format": "guide"|"summary", "overview": {"text", "sources", "code"}, "steps": [...], "next_topics": [...]}`, only when writing produced a usable answer. Source indexes match the numbered links in `result`. The overview and each step have a `code` list of `{"language", "text"}`, which can be empty |
| `thread` | `{"id": "..."}`, when the search is saved. `id` is the thread that has the search |
| `error` | `{"code": "langfuse_auth", "message": "..."}`, only if something failed |
| `done` | `{}`, always last |

Clients can show the links as soon as `result` arrives. The `writing` status means notes exist and writing is in progress. The `answer` event comes later only when writing succeeded, and always before `done`.

The `code` of an `error` event says what kind of problem it is, so the web page can show its own
text in the reader's language. The `message` is the same English line the CLI prints.

| Code | Meaning |
| --- | --- |
| `gateway_auth` | The AI gateway rejected `GATEWAY_API_KEY` (HTTP 401 or 403) |
| `gateway_model` | The gateway does not know `GATEWAY_MODEL` |
| `gateway_unreachable` | The gateway could not be reached, timed out, failed its TLS check or answered with an error |
| `gateway_paused` | Calls are paused after several gateway failures in a row |
| `langfuse_auth` | Langfuse rejected `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` |
| `langfuse_unreachable` | Langfuse could not be reached or failed its TLS check |
| `langfuse_prompt_missing` | A prompt with the `production` label is missing (run `scripts/upload_prompts.py`) |
| `langfuse_prompt_type` | A prompt labelled `production` exists but is not `type="chat"` (delete the text prompt in the Langfuse UI, then run `scripts/upload_prompts.py`) |
| `langfuse_error` | Langfuse answered a prompt fetch with another error |
| `thread_not_found` | The `thread_id` does not exist or the thread was deleted |
| `internal` | Anything else. The message is generic and the details are only in the API log |

From a browser:

```js
const es = new EventSource("/research/stream?topic=" + encodeURIComponent("vector databases"));
es.addEventListener("search", (e) => console.log("searched", JSON.parse(e.data)));
es.addEventListener("result", (e) => console.log(JSON.parse(e.data).resources));
es.addEventListener("done", () => es.close()); // otherwise EventSource reconnects
```

### Threads

A thread is one or more searches that belong together. The first completed search makes the thread, and its topic
is the title. A failed search is not saved. The CLI saves each run as a new thread. Each search is independent: the
agent does not use the earlier searches of the thread.

| Request | What it does |
| --- | --- |
| `GET /research/threads` | Lists the 100 threads used last: `[{"id", "title", "updated_at"}, ...]` |
| `GET /research/threads/{id}` | Returns `{"id", "title", "runs"}`. Each run has the topic, the links, the crawled pages and the answer. The oldest run is first |
| `DELETE /research/threads/{id}` | Hides the thread. Returns 204 |

Delete is a soft delete: it sets `deleted_at`, and the thread and its searches stay in the store. Nothing erases
them later. A thread that does not exist or is deleted gives 404.

`GET /healthz` returns `{"status": "ok"}`. Interactive docs are at `/docs`.
The API has no authentication, so keep it on a trusted network or behind a reverse proxy.
If that proxy is nginx, the `X-Accel-Buffering: no` header the API sends already turns off buffering.

## Web app

`web/` is a small React app (Vite, Tailwind, shadcn/ui): one search field, an orb while the
agent works, each finished step as it arrives, then the list of links. The list of [threads](#threads) is on the
left; on a narrow screen, a button in the header opens it. The address has the open thread (`?thread=...`). A search
adds to the open thread, and **New thread** starts an empty one.

```bash
cd web
npm install
npm run dev          # http://localhost:5173, proxies /research to http://127.0.0.1:8000
API_URL=http://other-host:8000 npm run dev   # point the dev proxy elsewhere
npm run mock-api     # a fake API on port 8000 that streams canned events, for UI work
MOCK_FAIL=langfuse_auth npm run mock-api   # ends each run with that error code, to see its toast
```

When a run fails, the page shows a toast with what went wrong and which setting to check.
Every text on the page, the toasts included, lives in `web/src/i18n/`, one file per language
(`en.ts`, `es.ts`, `de.ts`, `sl.ts`). Texts with a number are small functions that use
`plural()`, so each language gets its own plural forms. The page picks the
browser's language and falls back to English; `?lang=sl` in the address forces one.
Regional tags such as `de-AT` and `es-MX` use the matching language. An unknown `?lang=`
falls back to English. To add a language, copy `en.ts`, translate it and add it to
`catalogs` in `locale.ts`. TypeScript fails the build when a language file misses a text.

With Docker, `docker compose up -d web` serves the built app on http://localhost:8080
(`WEB_PORT` to change) and proxies `/research` to the `api` service, so no CORS setup is needed.

## Search

`ostra_agent/search.py` has one function per backend and one that falls back between them:

| Function | What it does |
| --- | --- |
| `search_searxng(query, max_results)` | Calls `GET {SEARXNG_URL}/search?q=...&format=json` on a SearXNG instance. |
| `search_duckduckgo(query, max_results)` | Uses the `ddgs` library. |
| `search_web(query, max_results)` | Tries the backends named in `SEARCH_PROVIDERS`, in order, and returns the first non-empty result; `[]` if all fail. |

The fallback is per query: a SearXNG error or empty result only sends that query to DuckDuckGo.
Without `SEARXNG_URL` (for example a local `uv run` without Docker) SearXNG is skipped and DuckDuckGo is used.
To add a backend, see [Extending](#extending).

With Docker, compose runs SearXNG as the `searxng` service with [`searxng/settings.yml`](searxng/settings.yml)
(JSON API on, rate limiter off). It publishes no port, so only the agent containers reach it.
Compose has a development secret for it. To use your own, put it in `.env` (git-ignored):

```bash
echo "SEARXNG_SECRET=$(openssl rand -hex 32)" >> .env
```

Optionally set `SEARXNG_CONTACT_URL` (a URL or `mailto:` address) in `.env` too: SearXNG's Wikipedia,
Wikidata and OpenStreetMap engines stay off without one.

## Configuration

Each setting comes from the first of these places that has a value:

1. Environment variables.
2. `.env` in the working directory. Use it for secrets and private addresses.
3. `config/local.py` or `config/prod.py`, selected with `ENVIRONMENT` (`local` or `prod`).
4. `config/base.py`, then the default in `Settings`.

To change a value for one environment, put it in that file. Commit the file, and do not put secrets in it:

```python
CONFIG: dict[str, object] = {"max_links": 5, "num_queries": 2}
```

The settings are checked on start: a missing or invalid value stops the program with one line per problem.

| Variable | Default | Meaning |
| --- | --- | --- |
| `GATEWAY_BASE_URL` | required | OpenAI route of your Langfuse AI Gateway, ending in `/openai/v1` |
| `GATEWAY_API_KEY` | required | Gateway key, sent as a `Bearer` token |
| `GATEWAY_MODEL` | `ollama:qwen3.5:9b` | Model id on the gateway, as `<connection>:<model>` |
| `GATEWAY_TIMEOUT` | `120` | Seconds to wait for one model answer |
| `RESEARCH_NUM_QUERIES` | `4` | Search queries the model writes |
| `RESEARCH_NUM_RELATED_TOPICS` | `3` | Related topics the model suggests; each is searched too (`0` turns this off) |
| `RESEARCH_RESULTS_PER_QUERY` | `8` | Results fetched per query |
| `RESEARCH_MAX_LINKS` | `10` | Links returned |
| `RESEARCH_MAX_SOURCES` | `5` | Top ranked pages to read through ostra-crawler after ranking |
| `RESEARCH_MAX_PARALLEL_FETCHES` | `3` | How many of those pages to fetch at once, and how many note-extraction model calls to run at once (maximum 5; ostra-crawler allows 5 active crawls per client) |
| `RESEARCH_MAX_PAGE_CHARS` | `15000` | Max Markdown characters sent to the model when extracting notes from one page |
| `SEARCH_PROVIDERS` | `searxng,duckduckgo` | Search backends, tried in this order |
| `SEARXNG_URL` | unset (`http://searxng:8080` in compose) | SearXNG base URL; unset skips SearXNG |
| `SEARCH_TIMEOUT` | `10` | Seconds per search request |
| `SEARXNG_SECRET` | a development value in compose | SearXNG `server.secret_key` |
| `API_HOST` / `API_PORT` | `127.0.0.1` / `8000` | Where `ostra-agent-api` listens |
| `LANGFUSE_BASE_URL` | required | Your Langfuse server: prompts come from it, traces go to it |
| `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` | required | Langfuse project keys |
| `OSTRA_CRAWLER_MCP_URL` | unset | MCP endpoint of ostra-crawler; unset turns page fetching off |
| `OSTRA_CRAWLER_API_KEY` | empty | ostra-crawler API key, sent as `X-Api-Key` |
| `OSTRA_CRAWLER_TIMEOUT` | `70` | Seconds to wait for one crawler call |
| `DATABASE_URL` | unset (the `postgres` service in compose) | Postgres for checkpoints and memories; unset keeps them in memory |
| `ENVIRONMENT` | `local` | Where the app runs. Only `local` may use the `USER_ID` stand-in; any other value stops start until authentication is configured |
| `USER_ID` | `local` | The user memories are saved for. Used until authentication exists, and only when `ENVIRONMENT` is `local` |
| `POSTGRES_PASSWORD` | a development value in compose | Password of the `postgres` service |

[`.env.example`](.env.example) lists the values that belong in `.env`. The `RESEARCH_*` settings belong in the
config files, where the name has no prefix and is lowercase: `RESEARCH_MAX_LINKS` is `max_links`. Use the
variable only to change a value for one run.
`LL_NUM_QUERIES`, `LL_NUM_RELATED_TOPICS`, `LL_RESULTS_PER_QUERY` and `LL_MAX_LINKS` are the old names
of the `RESEARCH_*` settings. They still work.

## Memory

Each run is checkpointed by its thread id, and when it finishes the `remember` step saves it in the
LangGraph store under the namespace `("users", USER_ID, "research")`, keyed by the run's id.
Each memory holds the topic, the related topics, the links, the crawled pages, the answer, `created_at` and the
`thread_id` of its [thread](#threads). The threads are in the namespace `("users", USER_ID, "threads")`, with a
`title` and `deleted_at`. Runs from before threads existed have no thread, so no list shows them.

With `DATABASE_URL` set, both go to Postgres (`PostgresSaver` and `PostgresStore`, tables created on start).
Without it they stay in memory and are lost when the process ends.

`USER_ID` stands in for a real user until the app has authentication; then the user id will come from the login.
This stand-in is allowed only when `ENVIRONMENT` is `local` (the default). Names are stripped and lowercased, so ` Local ` still counts as local.
Any other `ENVIRONMENT` (`staging`, `production`, …) stops the program on start with `Configure authentication for environment '…'`, even if `USER_ID` is set. A static user id is not authentication.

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

- The CLI prints one line and exits with status 1. A certificate that cannot be verified names
  `GATEWAY_BASE_URL` instead of a traceback. The API sends that same line as the error event.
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

The agent uses chat prompts (`system` + `user` roles), each in the version labelled `production`:

| Name | Used by | Variables |
| --- | --- | --- |
| `related-topics` | `expand_topics` | `{{topic}}`, `{{k}}` (how many topics) |
| `plan-queries` | `plan` | `{{topic}}`, `{{k}}` (how many queries) |
| `rank-results` | `rank` | `{{topic}}`, `{{candidates}}` (the numbered search results), `{{k}}` (how many links) |
| `extract-notes` | `extract_notes` | `{{topic}}`, `{{title}}`, `{{url}}`, `{{markdown}}` (page text, may be cut short), `{{code}}` (the numbered code blocks of the page) |
| `write-answer` | `write_answer` | `{{topic}}`, `{{notes}}` (numbered page notes, with their code blocks) |

To create them, run this once on the host. The script is not in the Docker image, so
`docker compose run` cannot run it:

```bash
uv run python scripts/upload_prompts.py
```

If Langfuse still has an older `type="text"` prompt under any of these names, delete that prompt
in the Langfuse UI first. The upload script never falls back to text, and `--force` cannot replace
a text prompt with a chat one.

It uploads the starting chat prompts (in the script) as version 1 of each prompt, labelled
`production`. It skips a chat prompt that already exists in Langfuse. `--force` uploads it anyway
as a new version and moves the `production` label to it, which replaces what you edited in the UI.
From then on, edit the prompts in the Langfuse UI (Prompts), and move the `production` label to the
version the agent should use. You can also create them by hand in the UI: type "Chat", the names and
variables above. If you rename or remove a variable in the UI, the agent does not notice: the
`{{name}}` text is sent to the model as it is. Keep the variable names in the table.

`ask()` in `llm.py` fetches a prompt with `load_prompt()`, fills its variables with `prompt.compile(...)`,
and puts the prompt into the model call's metadata, so each trace shows which prompt version produced it.
The prompts live only in Langfuse: there is no copy in the code to fall back to. If Langfuse can't be
reached, the run stops with one line that says to check `LANGFUSE_BASE_URL` (a bad certificate says the
certificate could not be verified). A missing prompt fails with `Langfuse prompt '...' unavailable`.
The Langfuse package keeps a fetched prompt for 60 seconds, and if fetching again fails it keeps using
the copy it already has.

### Tracing

Every run of the agent is a trace: the `expand_topics`, `plan`, `search`, `rank`, `fetch_sources`, `extract_notes`,
`write_answer` and `remember` steps, and each model call with its prompt, answer, token counts and timing.
`tracing.run_config(run_id)` creates the Langfuse client from the settings and returns the
`CallbackHandler`, the run name `research`, and metadata with the session id and the `ostra-agent` tag. `research()` and the API pass it to
`research_graph.invoke()` / `research_graph.stream()` as `config=`, and LangGraph hands the handler to every step
and model call in that run. Each run's id is also its Langfuse session id, and traces are tagged `ostra-agent`.
The CLI calls `tracing.flush()` before it exits so the last trace is not lost.

The gateway records its own traces of the same model calls, tagged `ostra-agent` too. Its default "Usage"
recording mode keeps prompts and answers out of them; the agent's trace has those.

If your Langfuse or gateway uses a certificate from your own CA, the containers need it: mount a bundle with
your CA and the public roots read-only and set `SSL_CERT_FILE` to it.

## Docker

```bash
docker compose up -d --build                  # web app on http://localhost:8080, API on http://localhost:8000
docker compose run --rm agent "rust async programming"
docker compose run --rm agent "kubernetes operators" -n 5 --json --model ollama:llama3.1:8b
```

Compose has a development default for each value, so all services start without a `.env` file. A search also needs
your own gateway and Langfuse. Put these values in `.env`, then run the command again:

```bash
GATEWAY_BASE_URL=
GATEWAY_API_KEY=
LANGFUSE_BASE_URL=
LANGFUSE_PUBLIC_KEY=
LANGFUSE_SECRET_KEY=
```

Until then, a search stops with an error that names the value to check. The default passwords are public and only
for development: set `POSTGRES_PASSWORD` and `SEARXNG_SECRET` in `.env` for any other use. Postgres keeps the
password of its first start, so a later change needs a new `pgdata` volume.

The `agent` and `api` containers get all other settings from `.env` too. Compose replaces two of them, `SEARXNG_URL`
and `DATABASE_URL`, so the containers reach the `searxng` and `postgres` services.

Or without compose:

```bash
docker build -t ostra-agent .
docker run --rm --env-file .env ostra-agent "rust async programming"
```

### Reading pages with ostra-crawler

[ostra-crawler](https://github.com/zabukovecitdev/ostra-crawler) serves an MCP tool, `fetch_page`, that returns a
page as cleaned Markdown. `crawler.fetch_page(url)` calls it. The agent reaches the crawler over a shared Docker
network, `ostra-mcp`, so the crawler publishes no extra port:

1. Start ostra-crawler with its own `docker compose up -d`. That creates the network.
2. In this project's `.env`, set `COMPOSE_FILE=compose.yaml:compose.crawler.yaml` and `OSTRA_CRAWLER_API_KEY`
   (the crawler's `DASHBOARD_API_KEY`).
3. `docker compose up -d api` as usual.

Each call opens its own connection, so the agent still starts when the crawler is down.

## Extending

The graph is `build_research_agent()` in `graph.py`. The steps are functions in the `nodes/` package.

- **A node.** Write a function that reads `State` and returns the keys it changes. Register it in
  `build_research_agent()` with `add_node`, then connect it with `add_edge` or `add_conditional_edges`,
  the same way `expand_topics` and `search` are wired.
- **A prompt.** Add a `*_PROMPT_NAME` constant in `prompts.py` and the starting chat messages in
  `scripts/upload_prompts.py`. From the node, call `ask(Schema, that_name, ...)`. Upload it with the
  script on the host, then edit later versions in the Langfuse UI. The agent loads the version
  labelled `production`.
- **A search backend.** Add a function in `search.py`, next to `search_searxng`, that takes a query
  and `max_results` and returns `list[SearchHit]`. Register it in `PROVIDERS` and add its name to
  `SearchProvider` in `config/__init__.py`. `search_web` tries the names in `SEARCH_PROVIDERS`, in order.

## Development

[`CLAUDE.md`](CLAUDE.md) has the rules for code, docstrings and pull requests.

```bash
uv run pre-commit install   # once: runs the checks below before every commit
uv run ruff check . && uv run ruff format --check .
uv run mypy                 # strict type check of src, scripts and tests
uv run pytest               # also measures test coverage
cd web && npm test && npm run build && npm run lint
```

The quality rules live in `pyproject.toml`:

- **ruff** checks style, likely bugs, security issues, complexity and Google-style docstrings.
  `uv run ruff check --fix .` fixes much of it for you.
- **mypy** runs in strict mode, so every function in `src` and `scripts` needs type hints.
  Test functions may leave them out, but the code inside them is still checked.
- **pytest** fails when test coverage drops below the minimum in `[tool.coverage.report]`.
  New code needs tests.

Tests replace the model and the web search with small fake functions using pytest's `monkeypatch`,
so they need neither the gateway, Langfuse nor the network.

The same checks run on GitHub for every pull request and every push to `main`
(`.github/workflows/tests.yml`): ruff, mypy and pytest for the agent, and `npm test`, `npm run lint` and
`npm run build` for the web page.
