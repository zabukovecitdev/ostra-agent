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

/** Live fetch state for a ranked source, driven by `result` and `read` events. */
export type FetchStatus = 'reading' | 'read' | 'failed' | 'skipped_video' | 'not_fetched'

/** A ranked source with its crawl/fetch status for the sources sidebar. */
export type TrackedResource = Resource & {
  fetchStatus: FetchStatus
  /** Crawl failure message from a `read` event, when present. */
  error: string
  /** Full crawled Markdown from a successful `read` event. */
  markdown: string
}

/** Initial sidebar status for each ranked link. Videos are never crawled. */
export function trackResources(resources: Resource[]): TrackedResource[] {
  return resources.map((resource) => ({
    ...resource,
    fetchStatus: resource.kind === 'video' ? 'skipped_video' : 'not_fetched',
    error: '',
    markdown: '',
  }))
}

/** A code block or a command, copied from a page without changes. */
export type CodeBlock = {
  language: string
  text: string
}

/** Opening text of the final answer, with 1-based source indexes. */
export type Overview = {
  text: string
  sources: number[]
  code?: CodeBlock[]
}

/** One step in a learning guide. */
export type GuideStep = {
  title: string
  explanation: string
  try_this: string
  sources: number[]
  code?: CodeBlock[]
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
      resources?: TrackedResource[]
      answer?: Answer
    }
  | { phase: 'done'; topic: string; steps: Step[]; resources: TrackedResource[]; answer?: Answer }
  | {
      phase: 'error'
      topic: string
      steps: Step[]
      code: ErrorCode
      resources?: TrackedResource[]
      answer?: Answer
    }

/** One stream update folded into research state. */
export type ResearchEvent =
  | { type: 'status'; stage: Stage }
  | { type: 'topics'; related: string[] }
  | { type: 'plan'; queries: string[] }
  | { type: 'search'; query: string; hits: number; done: number; total: number }
  | { type: 'result'; resources: Resource[] }
  | {
      type: 'read'
      url: string
      ok: boolean
      done: number
      total: number
      /** 1-based ranked index when the API sends it. */
      index?: number
      error?: string
      /** Full crawled Markdown when the read succeeded. */
      markdown?: string
    }
  | { type: 'answer'; answer: Answer }
  | { type: 'error'; code: ErrorCode }
  | { type: 'disconnect' }
  | { type: 'done' }

/** The address of the API. Empty if the page and the API have the same address. */
export const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, '') ?? ''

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
  if (typeof overviewRaw.text !== 'string' || !overviewRaw.text.trim()) return null
  const overview: Overview = {
    text: overviewRaw.text.trim(),
    sources: numberList(overviewRaw.sources),
    code: codeBlockList(overviewRaw.code),
  }
  const steps = Array.isArray(data.steps) ? data.steps.flatMap((step) => parseGuideStep(step) ?? []) : []
  const next_topics = stringList(data.next_topics)
  return { format: data.format, overview, steps, next_topics }
}

/**
 * Folds one stream event into research state.
 * Links from `result` stay visible when a later API error or disconnect arrives.
 */
export function applyResearchEvent(state: ResearchState, topic: string, event: ResearchEvent): ResearchState {
  switch (event.type) {
    case 'status':
      if (state.phase !== 'running') return state
      // Searching keeps the plan's total so the label can show "0 of N" before the first hit.
      // Other stages clear both counters so reading does not reuse search progress.
      if (event.stage === 'searching') {
        return { ...state, stage: event.stage, done: 0 }
      }
      if (event.stage === 'reading') {
        return {
          ...state,
          stage: event.stage,
          done: 0,
          total: 0,
          resources: state.resources ? markNextReading(state.resources) : state.resources,
        }
      }
      if (event.stage === 'writing' && state.resources) {
        return {
          ...state,
          stage: event.stage,
          done: 0,
          total: 0,
          resources: clearInFlightReading(state.resources),
        }
      }
      return { ...state, stage: event.stage, done: 0, total: 0 }
    case 'topics': {
      if (state.phase !== 'running') return state
      const related = stringList(event.related)
      if (!related.length) return state
      return {
        ...state,
        steps: [...state.steps, { id: 'topics', label: t.steps.relatedTopics(related.length), tags: related }],
      }
    }
    case 'plan':
      if (state.phase !== 'running') return state
      return {
        ...state,
        total: event.queries.length,
        steps: [...state.steps, { id: 'plan', label: t.steps.plannedSearches(event.queries.length) }],
      }
    case 'search':
      if (state.phase !== 'running') return state
      return {
        ...state,
        done: event.done,
        total: event.total,
        steps: [
          ...state.steps,
          {
            id: `search-${event.done}`,
            label: t.steps.searched(event.query),
            detail: t.steps.results(event.hits),
          },
        ],
      }
    case 'result':
      if (state.phase !== 'running') return state
      return {
        ...state,
        resources: trackResources(event.resources),
        steps: [...state.steps, { id: 'rank', label: t.steps.pickedLinks(event.resources.length) }],
      }
    case 'read':
      if (state.phase !== 'running') return state
      return {
        ...state,
        done: event.done,
        total: event.total,
        resources: state.resources
          ? applyReadStatus(state.resources, event, state.stage === 'reading')
          : state.resources,
        steps: [
          ...state.steps,
          {
            id: `read-${event.done}`,
            label: t.steps.readPage(hostLabel(event.url)),
            detail: event.ok ? t.steps.readOk : t.steps.readFailed,
          },
        ],
      }
    case 'answer':
      return state.phase === 'running' ? { ...state, answer: event.answer } : state
    case 'error':
      return failWithNotice(state, topic, event.code)
    case 'disconnect':
      if (state.phase === 'running' && state.resources) return finishWithResources(state, topic)
      return failWithNotice(state, topic, 'service_unreachable')
    case 'done':
      if (state.phase !== 'running') return state
      if (state.resources?.length) return finishWithResources(state, topic)
      return { phase: 'error', topic, steps: state.steps, code: 'no_result' }
  }
}

function finishWithResources(
  state: Extract<ResearchState, { phase: 'running' }>,
  topic: string,
): Extract<ResearchState, { phase: 'done' }> {
  return {
    phase: 'done',
    topic,
    steps: state.steps,
    resources: clearInFlightReading(state.resources!),
    ...(state.answer ? { answer: state.answer } : {}),
  }
}

/** Marks the first crawlable unread source as in-flight. */
export function markNextReading(resources: TrackedResource[]): TrackedResource[] {
  // Never stack a second in-flight badge when one is already reading.
  if (resources.some((resource) => resource.fetchStatus === 'reading')) return resources
  const next = resources.findIndex((resource) => resource.fetchStatus === 'not_fetched')
  if (next < 0) return resources
  return resources.map((resource, i) =>
    i === next ? { ...resource, fetchStatus: 'reading' } : resource,
  )
}

/** Drops a transient `reading` badge once the run leaves the reading stage. */
export function clearInFlightReading(resources: TrackedResource[]): TrackedResource[] {
  return resources.map((resource) =>
    resource.fetchStatus === 'reading' ? { ...resource, fetchStatus: 'not_fetched' } : resource,
  )
}

/**
 * Applies one `read` event to ranked sources.
 * Prefers a valid 1-based `index`, then falls back to matching `url`.
 */
export function applyReadStatus(
  resources: TrackedResource[],
  event: Extract<ResearchEvent, { type: 'read' }>,
  continueReading: boolean,
): TrackedResource[] {
  const byIndex =
    typeof event.index === 'number' &&
    Number.isInteger(event.index) &&
    event.index >= 1 &&
    event.index <= resources.length
      ? event.index - 1
      : -1
  const index = byIndex >= 0 ? byIndex : resources.findIndex((resource) => resource.url === event.url)
  if (index < 0) return resources

  const error = typeof event.error === 'string' ? event.error : ''
  const markdown = typeof event.markdown === 'string' ? event.markdown : ''
  const updated = resources.map((resource, i) => {
    if (i !== index) return resource
    if (resource.fetchStatus === 'skipped_video') return resource
    return {
      ...resource,
      fetchStatus: event.ok ? ('read' as const) : ('failed' as const),
      error: event.ok ? '' : error,
      markdown: event.ok ? markdown : '',
    }
  })
  // Stop advancing when the batch is complete or another source is already in flight.
  if (!continueReading || event.done >= event.total) return updated
  return markNextReading(updated)
}

function failWithNotice(state: ResearchState, topic: string, code: ErrorCode): Extract<ResearchState, { phase: 'error' }> {
  const steps = 'steps' in state ? state.steps : []
  if (state.phase === 'running' && state.resources) {
    return {
      phase: 'error',
      topic,
      steps,
      code,
      resources: clearInFlightReading(state.resources),
      ...(state.answer ? { answer: state.answer } : {}),
    }
  }
  return { phase: 'error', topic, steps, code }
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
    code: codeBlockList(step.code),
  }
}

/**
 * Keeps the code blocks that have text.
 *
 * @param value The `code` value from the API.
 * @returns The correct code blocks in the same order.
 */
function codeBlockList(value: unknown): CodeBlock[] {
  if (!Array.isArray(value)) return []

  return value.flatMap((item: Partial<CodeBlock> | null) =>
    typeof item?.text === 'string' && item.text
      ? [{ language: typeof item.language === 'string' ? item.language : '', text: item.text }]
      : [],
  )
}

/** Keeps positive integers in order and drops duplicates. */
export function numberList(value: unknown): number[] {
  if (!Array.isArray(value)) return []
  const seen = new Set<number>()
  const out: number[] = []
  for (const item of value) {
    if (typeof item !== 'number' || !Number.isInteger(item) || item <= 0) continue
    if (seen.has(item)) continue
    seen.add(item)
    out.push(item)
  }
  return out
}

/** Keeps non-empty strings in order and drops duplicates. */
export function stringList(value: unknown): string[] {
  if (!Array.isArray(value)) return []
  const seen = new Set<string>()
  const out: string[] = []
  for (const item of value) {
    if (typeof item !== 'string') continue
    const text = item.trim()
    if (!text || seen.has(text)) continue
    seen.add(text)
    out.push(text)
  }
  return out
}

/** The thread for a search, and what to do when the search is saved. */
export type SearchThread = { id?: string; onSaved: (id: string) => void }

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
    (rawTopic: string, thread: SearchThread) => {
      const topic = rawTopic.trim()
      if (!topic) return
      close()

      const params = new URLSearchParams({ topic, max_links: String(maxLinks) })
      if (thread.id) params.set('thread_id', thread.id)
      const source = new EventSource(`${API_BASE}/research/stream?${params}`)
      sourceRef.current = source
      let finished = false

      setState({ phase: 'running', topic, stage: 'exploring', done: 0, total: 0, steps: [] })

      const update = (event: ResearchEvent) => {
        if (sourceRef.current !== source) return
        setState((s) => applyResearchEvent(s, topic, event))
      }

      source.addEventListener('status', (e) => {
        const stage = parseStage(readEventData(e))
        if (!stage) return
        update({ type: 'status', stage })
      })

      source.addEventListener('topics', (e) => {
        const payload = readEventData(e) as { related?: string[] } | null
        const related = payload?.related ?? []
        if (!related.length) return
        update({ type: 'topics', related })
      })

      source.addEventListener('plan', (e) => {
        const payload = readEventData(e) as { queries?: string[] } | null
        const queries = payload?.queries
        if (!queries) return
        update({ type: 'plan', queries })
      })

      source.addEventListener('search', (e) => {
        const payload = readEventData(e) as { query?: string; hits?: number; done?: number; total?: number } | null
        if (!payload || typeof payload.query !== 'string' || typeof payload.hits !== 'number') return
        if (typeof payload.done !== 'number' || typeof payload.total !== 'number') return
        update({
          type: 'search',
          query: payload.query,
          hits: payload.hits,
          done: payload.done,
          total: payload.total,
        })
      })

      // Links arrive first. Keep the run open so reading, writing and the answer can follow.
      source.addEventListener('result', (e) => {
        const payload = readEventData(e) as { resources?: Resource[] } | null
        const resources = payload?.resources
        if (!resources) return
        update({ type: 'result', resources })
      })

      source.addEventListener('read', (e) => {
        const payload = readEventData(e) as {
          url?: string
          ok?: boolean
          done?: number
          total?: number
          index?: number
          error?: string
          markdown?: string
        } | null
        if (!payload || typeof payload.url !== 'string') return
        if (typeof payload.ok !== 'boolean' || typeof payload.done !== 'number' || typeof payload.total !== 'number') {
          return
        }
        update({
          type: 'read',
          url: payload.url,
          ok: payload.ok,
          done: payload.done,
          total: payload.total,
          ...(typeof payload.index === 'number' ? { index: payload.index } : {}),
          ...(typeof payload.error === 'string' ? { error: payload.error } : {}),
          ...(typeof payload.markdown === 'string' ? { markdown: payload.markdown } : {}),
        })
      })

      source.addEventListener('answer', (e) => {
        const answer = parseAnswer(readEventData(e))
        if (!answer) return
        update({ type: 'answer', answer })
      })

      source.addEventListener('thread', (e) => {
        const payload = readEventData(e) as { id?: string } | null
        if (sourceRef.current === source && payload?.id) thread.onSaved(payload.id)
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
          update({ type: 'error', code: toErrorCode(code) })
          return
        }
        if (finished) return
        // Connection failed or dropped: stop EventSource from reconnecting.
        finished = true
        source.close()
        update({ type: 'disconnect' })
      })

      source.addEventListener('done', () => {
        finished = true
        source.close()
        update({ type: 'done' })
      })
    },
    [close, maxLinks],
  )

  const reset = useCallback(() => {
    close()
    setState({ phase: 'idle' })
  }, [close])

  const show = useCallback(
    (saved: ResearchState) => {
      close()
      setState(saved)
    },
    [close],
  )

  return { state, start, reset, show }
}

function hostLabel(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}
