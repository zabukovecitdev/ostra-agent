// A fake research API for working on the UI without Ollama or web search.
//
//   node scripts/mock-api.mjs            # serves on http://127.0.0.1:8000
//   MOCK_FAIL=1 node scripts/mock-api.mjs  # ends every run with an error event
//   MOCK_FAIL=langfuse_auth node scripts/mock-api.mjs  # ...with that error code
//
// It sends the same Server-Sent Events as GET /research/stream, with delays.
import http from 'node:http'

const port = Number(process.env.PORT ?? 8000)
const fail = process.env.MOCK_FAIL === '1' ? 'gateway_auth' : process.env.MOCK_FAIL
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const resources = [
  { url: 'https://doc.rust-lang.org/book/ch17-00-async-await.html', title: 'Async and Await - The Rust Programming Language', kind: 'documentation', reason: 'The official book chapter that introduces futures, async functions and await.' },
  { url: 'https://tokio.rs/tokio/tutorial', title: 'Tokio Tutorial', kind: 'tutorial', reason: 'Builds a small Redis clone step by step with the most used async runtime.' },
  { url: 'https://rust-lang.github.io/async-book/', title: 'Asynchronous Programming in Rust', kind: 'documentation', reason: 'Explains how futures, executors and pinning work under the hood.' },
  { url: 'https://without.boats/blog/why-async-rust/', title: 'Why async Rust?', kind: 'article', reason: 'A design history of async Rust from one of its authors.' },
  { url: 'https://fasterthanli.me/articles/understanding-rust-futures-by-going-way-too-deep', title: 'Understanding Rust futures by going way too deep', kind: 'article', reason: 'A long, hands-on walk through polling, wakers and executors.' },
]

http
  .createServer(async (req, res) => {
    const url = new URL(req.url, 'http://x')
    if (url.pathname === '/healthz') return res.end('{"status":"ok"}')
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
    if (fail) send('error', { code: fail, message: `Mock failure: ${fail}` })
    else send('result', { resources: resources.slice(0, max) })
    send('done', {})
    res.end()
  })
  .listen(port, '127.0.0.1', () => console.log(`mock research API on http://127.0.0.1:${port}`))
