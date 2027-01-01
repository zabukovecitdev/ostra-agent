import { useCallback, useEffect, useRef, useState } from 'react'
import { toast } from 'sonner'

import { t } from '@/i18n'
import { API_BASE, parseAnswer, trackResources, type ResearchState, type Resource } from '@/lib/research'

const THREADS_URL = `${API_BASE}/research/threads`
const ADDRESS_PARAMETER = 'thread'

/** One line in the list of threads. */
export type ThreadSummary = { id: string; title: string; updated_at: string }

/** One saved search of a thread. */
export type ResearchRun = {
  id: string
  topic: string
  resources: Resource[]
  fetched_sources: { index: number; markdown: string; error: string }[]
  answer: unknown
}

/** A thread with its searches. The oldest search is first. */
export type Thread = { id: string; title: string; runs: ResearchRun[] }

/**
 * Keeps the list of threads, the open thread and the thread in the address of the page.
 *
 * @param showRun Shows a saved search, or the start page for null. It must be a stable function.
 * @returns The threads, the open thread, the id of the shown search, and the functions that change them.
 */
export function useThreads(showRun: (run: ResearchRun | null) => void) {
  const [threads, setThreads] = useState<ThreadSummary[]>([])
  const [current, setCurrent] = useState<Thread | null>(null)
  const [shownRunId, setShownRunId] = useState<string | null>(null)
  const latestLoad = useRef(0)
  const latestRefresh = useRef(0)

  const refresh = useCallback(async () => {
    const thisRefresh = ++latestRefresh.current
    try {
      const list = await fetchThreads()
      if (thisRefresh === latestRefresh.current) setThreads(list)
    } catch {
      showProblem(t.errors.service_unreachable)
    }
  }, [])

  const select = useCallback(
    (run: ResearchRun | null) => {
      setShownRunId(run?.id ?? null)
      showRun(run)
    },
    [showRun],
  )

  const load = useCallback(
    async (id: string | null) => {
      const thisLoad = ++latestLoad.current
      setCurrent(id ? { id, title: '', runs: [] } : null)
      if (!id) return select(null)
      const thread = await fetchThread(id).catch(() => undefined)
      if (thisLoad !== latestLoad.current) return
      setCurrent(thread ?? null)
      select(thread?.runs.at(-1) ?? null)
      if (thread) return
      if (thread === null) writeAddress(null, 'replace')
      showProblem(thread === null ? t.errors.thread_not_found : t.errors.service_unreachable)
    },
    [select],
  )

  const open = useCallback(
    (id: string | null) => {
      writeAddress(id, 'push')
      void load(id)
    },
    [load],
  )

  const remove = useCallback(
    async (id: string) => {
      try {
        await deleteThread(id)
      } catch {
        showProblem({ title: t.threads.deleteFailed, description: t.errors.service_unreachable.description })

        return
      }
      if (readAddress() === id) {
        writeAddress(null, 'replace')
        void load(null)
      }
      await refresh()
    },
    [load, refresh],
  )

  const prepareSearch = useCallback(() => {
    latestLoad.current++
    setShownRunId(null)
  }, [])

  const forgetCurrent = useCallback(() => {
    writeAddress(null, 'replace')
    setCurrent(null)
    void refresh()
  }, [refresh])

  const showSaved = useCallback(
    async (id: string) => {
      const thisLoad = ++latestLoad.current
      writeAddress(id, 'replace')
      setCurrent((thread) => (thread?.id === id ? thread : { id, title: '', runs: [] }))
      void refresh()
      const thread = await fetchThread(id).catch(() => undefined)
      if (thisLoad !== latestLoad.current || thread === undefined) return
      setCurrent(thread)
      setShownRunId(thread?.runs.at(-1)?.id ?? null)
      if (!thread) writeAddress(null, 'replace')
    },
    [refresh],
  )

  useEffect(() => {
    void refresh()
    if (readAddress()) void load(readAddress())
    const followAddress = () => void load(readAddress())
    window.addEventListener('popstate', followAddress)

    return () => window.removeEventListener('popstate', followAddress)
  }, [load, refresh])

  return { threads, current, shownRunId, open, remove, select, prepareSearch, showSaved, forgetCurrent }
}

/**
 * Changes a saved search into the state of a completed search.
 *
 * @param run The saved search.
 * @returns The state for the page. It has no steps, because the log is not saved.
 */
export function savedRunState(run: ResearchRun): ResearchState {
  if (run.resources.length === 0) return { phase: 'error', topic: run.topic, steps: [], code: 'no_result' }
  const resources = trackResources(run.resources).map((resource, position) => {
    const page = run.fetched_sources.find((source) => source.index === position + 1)
    if (!page) return resource

    return {
      ...resource,
      fetchStatus: page.error ? ('failed' as const) : ('read' as const),
      error: page.error,
      markdown: page.markdown,
    }
  })

  return { phase: 'done', topic: run.topic, steps: [], resources, answer: parseAnswer(run.answer) ?? undefined }
}

/**
 * Gets the list of threads.
 *
 * @returns The threads. The thread that was used last is first.
 * @throws If the API does not answer or gives an error.
 */
async function fetchThreads(): Promise<ThreadSummary[]> {
  const response = await fetch(THREADS_URL)
  if (!response.ok) throw new Error(`HTTP ${response.status}`)

  return (await response.json()) as ThreadSummary[]
}

/**
 * Gets one thread with its searches.
 *
 * @param id The id of the thread.
 * @returns The thread. Null if it does not exist, is deleted, or the id is not correct.
 * @throws If the API does not answer or gives a different error.
 */
async function fetchThread(id: string): Promise<Thread | null> {
  const response = await fetch(`${THREADS_URL}/${encodeURIComponent(id)}`)
  if (response.status === 404 || response.status === 422) return null
  if (!response.ok) throw new Error(`HTTP ${response.status}`)

  return (await response.json()) as Thread
}

/**
 * Deletes a thread. A thread that is already deleted is not an error.
 *
 * @param id The id of the thread.
 * @throws If the API does not answer or gives an error.
 */
async function deleteThread(id: string): Promise<void> {
  const response = await fetch(`${THREADS_URL}/${encodeURIComponent(id)}`, { method: 'DELETE' })
  if (!response.ok && response.status !== 404) throw new Error(`HTTP ${response.status}`)
}

/**
 * Reads the open thread from the address of the page.
 *
 * @returns The id of the thread. Null for a new thread.
 */
function readAddress(): string | null {
  return new URLSearchParams(window.location.search).get(ADDRESS_PARAMETER)
}

/**
 * Puts the open thread in the address of the page.
 *
 * @param id The id of the thread. Null for a new thread.
 * @param mode `push` adds a step to the browser history. `replace` does not.
 */
function writeAddress(id: string | null, mode: 'push' | 'replace'): void {
  const url = new URL(window.location.href)
  if (id) url.searchParams.set(ADDRESS_PARAMETER, id)
  else url.searchParams.delete(ADDRESS_PARAMETER)
  window.history[mode === 'push' ? 'pushState' : 'replaceState'](null, '', url)
}

/**
 * Shows a problem with the threads. There is only one such message at a time.
 *
 * @param problem The title and the description.
 */
function showProblem(problem: { title: string; description: string }): void {
  toast.error(problem.title, { id: 'threads-error', description: problem.description })
}
