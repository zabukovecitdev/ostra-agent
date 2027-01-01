// A fake research API for working on the UI without Ollama or web search.
//
//   node scripts/mock-api.mjs            # serves on http://127.0.0.1:8000
//   MOCK_FAIL=1 node scripts/mock-api.mjs  # ends every run with an error event
//   MOCK_FAIL=langfuse_auth node scripts/mock-api.mjs  # ...with that error code
//   MOCK_FAIL_AFTER=1 node scripts/mock-api.mjs  # links first, then an error after result
//   MOCK_NO_ANSWER=1 node scripts/mock-api.mjs  # links only, no reading or answer
//
// It sends the same Server-Sent Events as GET /research/stream, with delays.
// Topics that match /learn|how to/i get a guide; other topics get a short summary.
import { randomUUID } from 'node:crypto'
import http from 'node:http'

const port = Number(process.env.PORT ?? 8000)
const fail = process.env.MOCK_FAIL === '1' ? 'gateway_auth' : process.env.MOCK_FAIL
const failAfter = process.env.MOCK_FAIL_AFTER === '1' ? 'gateway_unreachable' : process.env.MOCK_FAIL_AFTER
const noAnswer = process.env.MOCK_NO_ANSWER === '1'
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const resources = [
  { url: 'https://doc.rust-lang.org/book/ch17-00-async-await.html', title: 'Fundamentals of Asynchronous Programming in Rust', kind: 'documentation', reason: 'The official book chapter that introduces futures, async functions and await.' },
  { url: 'https://tokio.rs/tokio/tutorial', title: 'Tokio Tutorial', kind: 'tutorial', reason: 'Builds a small Redis clone step by step with the most used async runtime.' },
  {
    url: 'https://microsoft.github.io/windows-dev-docs/tokio-overview',
    title: 'Using Tokio for async I/O — overview and 非同期ランタイム patterns for networked services',
    kind: 'tutorial',
    reason: 'A long mixed-language title used to check two-line clamping in the compact source list.',
  },
  { url: 'https://rust-lang.github.io/async-book/', title: 'Asynchronous Programming in Rust', kind: 'documentation', reason: 'Explains how futures, executors and pinning work under the hood.' },
  { url: 'https://docs.rs/tokio/latest/tokio/', title: 'tokio - Rust', kind: 'reference', reason: 'API reference for the Tokio crate.' },
  { url: 'https://without.boats/blog/why-async-rust/', title: 'Why async Rust?', kind: 'article', reason: 'A design history of async Rust from one of its authors.' },
  { url: 'https://fasterthanli.me/articles/understanding-rust-futures-by-going-way-too-deep', title: 'Understanding Rust futures by going way too deep', kind: 'article', reason: 'A long, hands-on walk through polling, wakers and executors.' },
  { url: 'https://tokio.rs/', title: 'Tokio homepage', kind: 'reference', reason: 'Project home for the async runtime.' },
  { url: 'https://doc.rust-lang.org/std/future/trait.Future.html', title: 'Future in std::future - Rust', kind: 'documentation', reason: 'Standard library Future trait docs.' },
  { url: 'https://blog.rust-lang.org/2024/async/', title: 'Async Rust updates', kind: 'article', reason: 'Language team notes on async Rust.' },
]

function guideAnswer() {
  return {
    format: 'guide',
    overview: {
      text: 'Rust\'s asynchronous programming model allows you to write concurrent code that is both efficient and safe. Unlike traditional threading, async Rust uses a cooperative multitasking approach where tasks yield control at await points.',
      sources: [1],
    },
    steps: [
      {
        title: 'Understand Parallelism vs Concurrency',
        explanation: 'Concurrency is about dealing with multiple things at once; parallelism is about doing multiple things at once. Async Rust shines at concurrency for I/O-bound work.',
        try_this: 'List two I/O-bound tasks in an app you know and say whether they need threads or async tasks.',
        sources: [1],
      },
      {
        title: 'Define Asynchronous Functions',
        explanation: 'An async fn returns a Future. The body does not run until that future is polled by a runtime. Use .await to wait for other futures inside the function.',
        try_this: 'Write an async fn that performs a simple delay or mock network request to see it return a Future.',
        sources: [2],
        code: [
          { language: 'bash', text: 'cargo add tokio --features full' },
          { language: 'rust', text: '#[tokio::main]\nasync fn main() {\n    let greeting = say_hello().await;\n    println!("{greeting}");\n}\n\nasync fn say_hello() -> String {\n    "hello".to_string()\n}' },
        ],
      },
      {
        title: 'Run futures on Tokio',
        explanation: 'A runtime polls futures and wakes them when I/O is ready. Tokio is the most common choice for networking.',
        try_this: 'Follow the Tokio hello-world example and add a second task.',
        sources: [2, 5],
      },
      {
        title: 'Understand polling and pinning',
        explanation: 'Futures are polled until they return Ready. Pinning keeps self-referential futures safe while they run.',
        try_this: 'Read the Future trait docs and note the difference between Poll::Ready and Poll::Pending.',
        sources: [4, 9],
      },
      {
        title: 'Spawn and join tasks',
        explanation: 'Use tokio::spawn to run work in the background and join handles when you need the result.',
        try_this: 'Spawn two tasks that sleep for different times and print which finishes first.',
        sources: [5, 8],
      },
      {
        title: 'Avoid Blocking Calls',
        explanation: 'Do not call blocking operations like std::thread::sleep or heavy println! loops on the async runtime thread. Prefer async APIs or spawn_blocking.',
        try_this: 'Review a small async function and replace any synchronous blocking calls you find.',
        sources: [2],
      },
    ],
    next_topics: ['Async runtimes like Tokio or async-std', 'Task spawning and joining patterns', 'Error handling in async Rust'],
  }
}

function summaryAnswer() {
  return {
    format: 'summary',
    overview: {
      text: 'Tokio is an asynchronous runtime for the Rust programming language. It provides the building blocks needed for writing network applications without blocking threads. The runtime schedules tasks on a work-stealing thread pool and offers timers, TCP/UDP networking, and task spawning so most async Rust apps can use it as their executor.',
      sources: [1, 2, 3],
      code: [{ language: '', text: 'cargo add tokio --features full' }],
    },
    steps: [],
    next_topics: ['Tokio runtime configuration', 'Async synchronization primitives in Tokio', 'Using tokio::spawn and task management'],
  }
}

/** Sample crawled Markdown for mock `read` events (full text, not capped). */
function sampleMarkdown(resource, index) {
  return [
    `# ${resource.title}`,
    '',
    `Source index: ${index}`,
    '',
    resource.reason,
    '',
    '## Key ideas',
    '',
    '- Async Rust uses cooperative multitasking at `.await` points.',
    '- A runtime polls futures and wakes them when I/O is ready.',
    '- Prefer non-blocking APIs on the async executor thread.',
    '',
    `Read more at ${resource.url}`,
  ].join('\n')
}

/** The saved threads, with the thread that was used last first. They are lost when the mock stops. */
const threads = []

/**
 * Answers the requests that list, open and delete threads.
 *
 * @param req The request.
 * @param res The response.
 * @param id The id of the thread. Undefined for the list.
 */
function answerThreads(req, res, id) {
  const sendJson = (value) => res.writeHead(200, { 'Content-Type': 'application/json' }).end(JSON.stringify(value))
  const visible = threads.filter((thread) => !thread.deleted)
  if (!id) return sendJson(visible.map(({ id, title, updated_at }) => ({ id, title, updated_at })))
  const thread = visible.find((item) => item.id === id)
  if (!thread) return res.writeHead(404).end()
  if (req.method !== 'DELETE') return sendJson(thread)
  thread.deleted = true
  res.writeHead(204).end()
}

/**
 * Saves a completed search in its thread.
 *
 * @param threadId The id of the thread. Null makes a new thread.
 * @param run The search, without its id.
 * @returns The id of the thread.
 */
function saveRun(threadId, run) {
  const position = threads.findIndex((item) => item.id === threadId)
  const thread = position < 0 ? { id: randomUUID(), title: run.topic, runs: [] } : threads.splice(position, 1)[0]
  thread.runs.push({ id: randomUUID(), ...run })
  thread.updated_at = new Date().toISOString()
  threads.unshift(thread)

  return thread.id
}

http
  .createServer(async (req, res) => {
    const url = new URL(req.url, 'http://x')
    if (url.pathname === '/healthz') return res.end('{"status":"ok"}')
    const threadPath = url.pathname.match(/^\/research\/threads(?:\/([^/]+))?$/)
    if (threadPath) return answerThreads(req, res, threadPath[1])
    if (url.pathname !== '/research/stream') return res.writeHead(404).end()

    const topic = url.searchParams.get('topic') ?? 'rust async'
    const max = Number(url.searchParams.get('max_links') ?? 10)
    res.writeHead(200, { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-cache' })
    const send = (event, data) => res.write(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`)

    const queries = [`${topic} tutorial`, `${topic} official documentation`, `${topic} explained`, `${topic} best practices`]
    const related = ['Futures and the Poll trait', 'Tokio runtime internals', 'Pinning in Rust']
    send('status', { stage: 'exploring' })
    await sleep(1200)
    send('topics', { related })
    send('status', { stage: 'planning' })
    await sleep(1400)
    queries.push(...related)
    send('plan', { queries })
    send('status', { stage: 'searching' })
    for (const [i, query] of queries.entries()) {
      await sleep(700 + Math.random() * 600)
      send('search', { query, hits: 8 - i, done: i + 1, total: queries.length })
    }
    send('status', { stage: 'ranking' })
    await sleep(1800)
    if (fail) {
      send('error', { code: fail, message: `Mock failure: ${fail}` })
      send('done', {})
      return res.end()
    }

    const picked = resources.slice(0, max)
    send('result', { resources: picked })

    if (failAfter) {
      send('status', { stage: 'reading' })
      await sleep(600)
      send('error', { code: failAfter, message: `Mock failure after result: ${failAfter}` })
      send('done', {})
      return res.end()
    }

    const run = { topic, related_topics: related, resources: picked, fetched_sources: [], answer: null }
    if (!noAnswer) {
      send('status', { stage: 'reading' })
      const toRead = picked.slice(0, Math.min(3, picked.length))
      for (const [i, resource] of toRead.entries()) {
        await sleep(500 + Math.random() * 400)
        // Ranked index matches the 1-based position in the result list.
        const index = picked.indexOf(resource) + 1
        const ok = i !== 1
        const markdown = ok ? sampleMarkdown(resource, index) : ''
        const error = ok ? '' : 'Mock crawl failed: page was not ready in time'
        run.fetched_sources.push({ index, url: resource.url, title: resource.title, markdown, error })
        send('read', { index, url: resource.url, ok, done: i + 1, total: toRead.length, markdown, error })
      }
      send('status', { stage: 'writing' })
      await sleep(1200)
      run.answer = /learn|how to/i.test(topic) ? guideAnswer() : summaryAnswer()
      send('answer', run.answer)
    }
    send('thread', { id: saveRun(url.searchParams.get('thread_id'), run) })

    send('done', {})
    res.end()
  })
  .listen(port, '127.0.0.1', () => console.log(`mock research API on http://127.0.0.1:${port}`))
