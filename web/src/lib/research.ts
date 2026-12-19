import { useCallback, useEffect, useRef, useState } from 'react'

import { toErrorCode, type ErrorCode } from '@/i18n'

/** One link the agent picked, as the API's `result` event sends it. */
export type Resource = {
  url: string
  title: string
  kind: string
  reason: string
}

export type Stage = 'exploring' | 'planning' | 'searching' | 'ranking'

/** A finished step, shown in the timeline. `tags` are shown as chips under it. */
export type Step = { id: string; label: string; detail?: string; tags?: string[] }

export type ResearchState =
  | { phase: 'idle' }
  | { phase: 'running'; topic: string; stage: Stage; done: number; total: number; steps: Step[] }
  | { phase: 'done'; topic: string; steps: Step[]; resources: Resource[] }
  | { phase: 'error'; topic: string; steps: Step[]; code: ErrorCode }

const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, '') ?? ''

function plural(n: number, word: string, many = `${word}s`) {
  return `${n} ${n === 1 ? word : many}`
}

/**
 * Runs one research request against `GET /research/stream` and folds its
 * Server-Sent Events into a single state object.
 */
export function useResearch(maxLinks = 10) {
  const [state, setState] = useState<ResearchState>({ phase: 'idle' })
  const sourceRef = useRef<EventSource | null>(null)

  const close = useCallback(() => {
    sourceRef.current?.close()
    sourceRef.current = null
  }, [])

  useEffect(() => close, [close])

  const start = useCallback(
    (rawTopic: string) => {
      const topic = rawTopic.trim()
      if (!topic) return
      close()

      const params = new URLSearchParams({ topic, max_links: String(maxLinks) })
      const source = new EventSource(`${API_BASE}/research/stream?${params}`)
      sourceRef.current = source
      let finished = false

      setState({ phase: 'running', topic, stage: 'exploring', done: 0, total: 0, steps: [] })

      const update = (fn: (s: ResearchState) => ResearchState) => {
        if (sourceRef.current === source) setState(fn)
      }
      const parse = (e: Event) => JSON.parse((e as MessageEvent<string>).data)

      source.addEventListener('status', (e) => {
        const { stage } = parse(e) as { stage: Stage }
        update((s) => (s.phase === 'running' ? { ...s, stage } : s))
      })

      source.addEventListener('topics', (e) => {
        const { related } = parse(e) as { related: string[] }
        if (!related.length) return
        update((s) =>
          s.phase === 'running'
            ? {
                ...s,
                steps: [
                  ...s.steps,
                  { id: 'topics', label: `Found ${plural(related.length, 'related topic')}`, tags: related },
                ],
              }
            : s,
        )
      })

      source.addEventListener('plan', (e) => {
        const { queries } = parse(e) as { queries: string[] }
        update((s) =>
          s.phase === 'running'
            ? {
                ...s,
                total: queries.length,
                steps: [...s.steps, { id: 'plan', label: `Planned ${plural(queries.length, 'search', 'searches')}` }],
              }
            : s,
        )
      })

      source.addEventListener('search', (e) => {
        const { query, hits, done, total } = parse(e) as { query: string; hits: number; done: number; total: number }
        update((s) =>
          s.phase === 'running'
            ? {
                ...s,
                done,
                total,
                steps: [
                  ...s.steps,
                  { id: `search-${done}`, label: `Searched “${query}”`, detail: plural(hits, 'result') },
                ],
              }
            : s,
        )
      })

      source.addEventListener('result', (e) => {
        const { resources } = parse(e) as { resources: Resource[] }
        finished = true
        update((s) =>
          s.phase === 'running'
            ? {
                phase: 'done',
                topic,
                resources,
                steps: [...s.steps, { id: 'rank', label: `Picked the best ${plural(resources.length, 'link')}` }],
              }
            : s,
        )
      })

      // The API's own `error` event carries a code and an English message. The page
      // shows the code's text in the reader's language and logs the English one.
      // EventSource also fires a plain `error` (no data) when the connection drops,
      // which we handle below.
      source.addEventListener('error', (e) => {
        const data = (e as MessageEvent<string>).data
        if (typeof data === 'string' && data) {
          finished = true
          const { code, message } = JSON.parse(data) as { code?: string; message?: string }
          console.error(`research failed (${code ?? 'no code'}): ${message ?? ''}`)
          update((s) => ({ phase: 'error', topic, steps: 'steps' in s ? s.steps : [], code: toErrorCode(code) }))
          return
        }
        if (finished) return
        // Connection failed or dropped before a result: stop EventSource from reconnecting.
        finished = true
        source.close()
        update((s) => ({
          phase: 'error',
          topic,
          steps: 'steps' in s ? s.steps : [],
          code: 'service_unreachable',
        }))
      })

      source.addEventListener('done', () => {
        finished = true
        source.close()
        update((s) =>
          s.phase === 'running'
            ? { phase: 'error', topic, steps: s.steps, code: 'no_result' }
            : s,
        )
      })
    },
    [close, maxLinks],
  )

  const reset = useCallback(() => {
    close()
    setState({ phase: 'idle' })
  }, [close])

  return { state, start, reset }
}
