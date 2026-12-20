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

/** Opening text of the final answer, with 1-based source indexes. */
export type Overview = {
  text: string
  sources: number[]
}

/** One step in a learning guide. */
export type GuideStep = {
  title: string
  explanation: string
  try_this: string
  sources: number[]
}

/**
 * The guide or summary from the API's `answer` event.
 * Source indexes match the numbered links in `result`.
 */
export type Answer = {
  format: 'guide' | 'summary'
  overview: Overview
  steps: GuideStep[]
  next_topics: string[]
}

export type Stage = 'exploring' | 'planning' | 'searching' | 'ranking' | 'reading' | 'writing'

/** A finished step, shown in the timeline. `tags` are shown as chips under it. */
export type Step = { id: string; label: string; detail?: string; tags?: string[] }

export type ResearchState =
  | { phase: 'idle' }
  | {
      phase: 'running'
      topic: string
      stage: Stage
      done: number
      total: number
      steps: Step[]
      resources?: Resource[]
      answer?: Answer
    }
  | { phase: 'done'; topic: string; steps: Step[]; resources: Resource[]; answer?: Answer }
  | { phase: 'error'; topic: string; steps: Step[]; code: ErrorCode }

const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, '') ?? ''

const stages: Stage[] = ['exploring', 'planning', 'searching', 'ranking', 'reading', 'writing']

/** Turns a status payload into a known stage, or null when the stage is missing or unknown. */
export function parseStage(payload: unknown): Stage | null {
  if (!payload || typeof payload !== 'object') return null
  const stage = (payload as { stage?: unknown }).stage
  return stages.includes(stage as Stage) ? (stage as Stage) : null
}

/** Turns an `answer` event payload into an Answer, or null when the shape is wrong. */
export function parseAnswer(payload: unknown): Answer | null {
  if (!payload || typeof payload !== 'object') return null
  const data = payload as Record<string, unknown>
  if (data.format !== 'guide' && data.format !== 'summary') return null
  if (!data.overview || typeof data.overview !== 'object') return null
  const overviewRaw = data.overview as Record<string, unknown>
  if (typeof overviewRaw.text !== 'string') return null
  const overview: Overview = {
    text: overviewRaw.text,
    sources: numberList(overviewRaw.sources),
  }
  const steps = Array.isArray(data.steps) ? data.steps.flatMap((step) => parseGuideStep(step) ?? []) : []
  const next_topics = stringList(data.next_topics)
  return { format: data.format, overview, steps, next_topics }
}

function parseGuideStep(value: unknown): GuideStep | null {
  if (!value || typeof value !== 'object') return null
  const step = value as Record<string, unknown>
  if (typeof step.title !== 'string' || typeof step.explanation !== 'string') return null
  return {
    title: step.title,
    explanation: step.explanation,
    try_this: typeof step.try_this === 'string' ? step.try_this : '',
    sources: numberList(step.sources),
  }
}

function numberList(value: unknown): number[] {
  if (!Array.isArray(value)) return []
  return value.filter((item): item is number => typeof item === 'number' && Number.isInteger(item) && item > 0)
}

function stringList(value: unknown): string[] {
  if (!Array.isArray(value)) return []
  return value.filter((item): item is string => typeof item === 'string' && item.trim().length > 0)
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
      let hasResources = false

      setState({ phase: 'running', topic, stage: 'exploring', done: 0, total: 0, steps: [] })

      const update = (fn: (s: ResearchState) => ResearchState) => {
        if (sourceRef.current === source) setState(fn)
      }

      const finishWithResources = () => {
        update((s) => {
          if (s.phase !== 'running' || !s.resources) return s
          return {
            phase: 'done',
            topic,
            steps: s.steps,
            resources: s.resources,
            ...(s.answer ? { answer: s.answer } : {}),
          }
        })
      }

      source.addEventListener('status', (e) => {
        const stage = parseStage(readEventData(e))
        if (!stage) return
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

      // Links arrive first. Keep the run open so reading, writing and the answer can follow.
      source.addEventListener('result', (e) => {
        const payload = readEventData(e) as { resources?: Resource[] } | null
        const resources = payload?.resources
        if (!resources) return
        hasResources = true
        update((s) =>
          s.phase === 'running'
            ? {
                ...s,
                resources,
                steps: [...s.steps, { id: 'rank', label: t.steps.pickedLinks(resources.length) }],
              }
            : s,
        )
      })

      source.addEventListener('read', (e) => {
        const payload = readEventData(e) as { url?: string; ok?: boolean; done?: number; total?: number } | null
        if (!payload || typeof payload.url !== 'string') return
        if (typeof payload.ok !== 'boolean' || typeof payload.done !== 'number' || typeof payload.total !== 'number') {
          return
        }
        const { url, ok, done, total } = payload
        update((s) =>
          s.phase === 'running'
            ? {
                ...s,
                done,
                total,
                steps: [
                  ...s.steps,
                  {
                    id: `read-${done}`,
                    label: t.steps.readPage(hostLabel(url)),
                    detail: ok ? t.steps.readOk : t.steps.readFailed,
                  },
                ],
              }
            : s,
        )
      })

      source.addEventListener('answer', (e) => {
        const answer = parseAnswer(readEventData(e))
        if (!answer) return
        update((s) => (s.phase === 'running' ? { ...s, answer } : s))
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
        // Connection failed or dropped: stop EventSource from reconnecting.
        finished = true
        source.close()
        if (hasResources) {
          finishWithResources()
          return
        }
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
        update((s) => {
          if (s.phase !== 'running') return s
          if (s.resources) {
            return {
              phase: 'done',
              topic,
              steps: s.steps,
              resources: s.resources,
              ...(s.answer ? { answer: s.answer } : {}),
            }
          }
          return { phase: 'error', topic, steps: s.steps, code: 'no_result' }
        })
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

function hostLabel(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}
