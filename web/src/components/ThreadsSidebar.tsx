import { useRef } from 'react'
import { Plus, Trash2 } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { t } from '@/i18n'
import type { ResearchRun, ThreadSummary } from '@/lib/threads'
import { cn } from '@/lib/utils'

/** The id that the button in the header uses to open the list on a narrow screen. */
export const THREADS_SIDEBAR_ID = 'threads-sidebar'

/**
 * Shows the list of threads. It is docked on a wide screen and opens as a drawer on a narrow screen.
 *
 * @param props.threads The threads. The thread that was used last is first.
 * @param props.currentId The id of the open thread.
 * @param props.running True during a search. Then the user cannot leave or delete the open thread.
 * @param props.onOpen Opens a thread, or a new thread for null.
 * @param props.onDelete Deletes a thread.
 * @returns The sidebar.
 */
export function ThreadsSidebar({
  threads,
  currentId,
  running,
  onOpen,
  onDelete,
}: {
  threads: ThreadSummary[]
  currentId?: string
  running: boolean
  onOpen: (id: string | null) => void
  onDelete: (id: string) => void
}) {
  const sidebarRef = useRef<HTMLElement>(null)

  /** Opens a thread and closes the drawer. */
  function choose(id: string | null) {
    sidebarRef.current?.hidePopover?.()
    onOpen(id)
  }

  return (
    <nav
      ref={sidebarRef}
      id={THREADS_SIDEBAR_ID}
      popover="auto"
      aria-label={t.threads.label}
      className="border-border bg-card text-foreground inset-y-0 right-auto left-0 m-0 h-dvh max-h-none w-64 shrink-0 flex-col gap-3 border-0 border-r p-3 backdrop:bg-black/30 open:flex xl:static xl:flex xl:h-full"
    >
      <Button variant="outline" className="w-full justify-start" disabled={running} onClick={() => choose(null)}>
        <Plus aria-hidden />
        {t.threads.new}
      </Button>
      {threads.length === 0 && <p className="text-muted-foreground px-2 text-sm">{t.threads.empty}</p>}
      <ul className="min-h-0 flex-1 space-y-0.5 overflow-y-auto">
        {threads.map((thread) => (
          <ThreadItem
            key={thread.id}
            thread={thread}
            current={thread.id === currentId}
            running={running}
            onOpen={() => choose(thread.id)}
            onDelete={() => onDelete(thread.id)}
          />
        ))}
      </ul>
    </nav>
  )
}

/**
 * Shows the searches of the open thread as buttons. Shows nothing if the only search is on the page.
 *
 * @param props.runs The saved searches. The oldest search is first.
 * @param props.shownId The id of the search on the page. Null for a search that is not saved.
 * @param props.running True during a search. Then the buttons are disabled.
 * @param props.onSelect Shows a saved search.
 * @returns The buttons, or null.
 */
export function ThreadSearches({
  runs,
  shownId,
  running,
  onSelect,
}: {
  runs: ResearchRun[]
  shownId: string | null
  running: boolean
  onSelect: (run: ResearchRun) => void
}) {
  if (!runs.some((run) => run.id !== shownId)) return null

  return (
    <div role="group" aria-label={t.threads.searches} className="mb-6 flex flex-wrap gap-2">
      {runs.map((run) => (
        <button
          key={run.id}
          type="button"
          aria-pressed={run.id === shownId}
          disabled={running}
          title={run.topic}
          onClick={() => onSelect(run)}
          className={cn(
            'focus-visible:ring-brand max-w-60 truncate rounded-full px-3 py-1.5 text-xs font-medium transition-colors focus-visible:ring-2 focus-visible:outline-none disabled:opacity-50',
            run.id === shownId
              ? 'bg-brand-soft text-brand-soft-foreground'
              : 'bg-secondary text-muted-foreground hover:text-foreground',
          )}
        >
          {run.topic}
        </button>
      ))}
    </div>
  )
}

/**
 * Shows one thread with its delete button. The user must confirm the delete.
 *
 * @param props.thread The thread.
 * @param props.current True if this thread is open.
 * @param props.running True during a search.
 * @param props.onOpen Opens the thread.
 * @param props.onDelete Deletes the thread.
 * @returns The list item.
 */
function ThreadItem({
  thread,
  current,
  running,
  onOpen,
  onDelete,
}: {
  thread: ThreadSummary
  current: boolean
  running: boolean
  onOpen: () => void
  onDelete: () => void
}) {
  const dialogId = `delete-thread-${thread.id}`

  return (
    <li className={cn('hover:bg-muted flex items-center rounded-lg', current && 'bg-brand-soft')}>
      <button
        type="button"
        aria-current={current ? 'page' : undefined}
        disabled={running}
        title={thread.title}
        onClick={onOpen}
        className={cn(
          'focus-visible:ring-brand min-w-0 flex-1 truncate rounded-lg px-2.5 py-2 text-left text-sm focus-visible:ring-2 focus-visible:outline-none disabled:opacity-50',
          current && 'text-brand-soft-foreground font-medium',
        )}
      >
        {thread.title}
      </button>
      <button
        type="button"
        popoverTarget={dialogId}
        disabled={running && current}
        aria-label={t.threads.deleteThread(thread.title)}
        className="text-muted-foreground hover:text-destructive focus-visible:ring-brand mr-1 rounded-md p-1.5 transition-colors focus-visible:ring-2 focus-visible:outline-none disabled:opacity-50"
      >
        <Trash2 className="size-4" aria-hidden />
      </button>
      <div
        id={dialogId}
        popover="auto"
        role="dialog"
        aria-labelledby={`${dialogId}-title`}
        className="border-border bg-card text-foreground m-auto w-[min(24rem,calc(100vw-2rem))] rounded-xl border p-5 shadow-lg backdrop:bg-black/30"
      >
        <h2 id={`${dialogId}-title`} className="font-semibold">
          {t.threads.confirmDelete}
        </h2>
        <p className="mt-2 text-sm wrap-anywhere">{thread.title}</p>
        <p className="text-muted-foreground mt-2 text-sm">{t.threads.deleteNote}</p>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="outline" popoverTarget={dialogId} popoverTargetAction="hide">
            {t.threads.cancel}
          </Button>
          <Button variant="destructive" popoverTarget={dialogId} popoverTargetAction="hide" onClick={onDelete}>
            {t.threads.delete}
          </Button>
        </div>
      </div>
    </li>
  )
}
