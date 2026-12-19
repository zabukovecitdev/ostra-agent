import { useCallback, useEffect, useRef, useState } from 'react'

import { t, toErrorCode, type ErrorCode, type ResourceKind } from '@/i18n'

/** Parses one SSE `data:` payload. Invalid JSON is ignored instead of breaking the stream. */
export function readEventData(event: Event): unknown {
  const data = (event as MessageEvent<string>).data
  if (typeof data !== 'string' || !data) return null
  try {
    return JSON.parse(data) as unknown
  } catch {
    return null
  }
}

/** One link the agent picked, as the API's `result` event sends it. */
export type Resource = {
  url: string
  title: string
  kind: ResourceKind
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
      source.addEventListener('status', (e) => {
        const payload = readEventData(e) as { stage?: Stage } | null
        if (!payload?.stage) return
        const { stage } = payload
        update((s) => (s.phase === 'running' ? { ...s, stage } : s))
      })

      source.addEventListener('topics', (e) => {
        const payload = readEventData(e) as { related?: string[] } | null
        const related = payload?.related ?? []
        if (!related.length) return
        update((s) =>
          s.phase === 'running'
            ? {
                ...s,
                steps: [
                  ...s.steps,
                  { id: 'topics', label: t.steps.relatedTopics(related.length), tags: related },
                ],
              }
            : s,
        )
      })

      source.addEventListener('plan', (e) => {
        const payload = readEventData(e) as { queries?: string[] } | null
        const queries = payload?.queries
        if (!queries) return
        update((s) =>
          s.phase === 'running'
            ? {
                ...s,
                total: queries.length,
                steps: [...s.steps, { id: 'plan', label: t.steps.plannedSearches(queries.length) }],
              }
            : s,
        )
      })

      source.addEventListener('search', (e) => {
        const payload = readEventData(e) as { query?: string; hits?: number; done?: number; total?: number } | null
        if (!payload || typeof payload.query !== 'string' || typeof payload.hits !== 'number') return
        if (typeof payload.done !== 'number' || typeof payload.total !== 'number') return
        const { query, hits, done, total } = payload
        update((s) =>
          s.phase === 'running'
            ? {
                ...s,
                done,
                total,
                steps: [
                  ...s.steps,
                  { id: `search-${done}`, label: t.steps.searched(query), detail: t.steps.results(hits) },
                ],
              }
            : s,
        )
      })

      source.addEventListener('result', (e) => {
        const payload = readEventData(e) as { resources?: Resource[] } | null
        const resources = payload?.resources
        if (!resources) return
        finished = true
        update((s) =>
          s.phase === 'running'
            ? {
                phase: 'done',
                topic,
                resources,
                steps: [...s.steps, { id: 'rank', label: t.steps.pickedLinks(resources.length) }],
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
          source.close()
          const payload = readEventData(e) as { code?: string; message?: string } | null
          const code = payload?.code
          const message = payload?.message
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
