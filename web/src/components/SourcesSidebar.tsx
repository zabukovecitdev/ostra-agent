import { useEffect, useLayoutEffect, useRef } from 'react'

import { kindLabel, t } from '@/i18n'
import type { SourceHighlight } from '@/lib/highlight'
import type { FetchStatus, TrackedResource } from '@/lib/research'
import { cn } from '@/lib/utils'

export type SourcesVariant = 'dock' | 'drawer'

/** DOM id for a source row, scoped by layout variant to avoid duplicates. */
export function sourceElementId(variant: SourcesVariant, index: number): string {
  return `source-${variant}-${index}`
}

function hostname(url: string) {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}

function statusPillClass(status: FetchStatus): string {
  switch (status) {
    case 'reading':
      return 'bg-brand-soft text-brand-soft-foreground'
    case 'read':
      return 'bg-success-soft text-success-foreground'
    case 'failed':
      return 'bg-destructive/10 text-destructive'
    case 'skipped_video':
      return 'bg-secondary text-secondary-foreground'
    case 'not_fetched':
      return 'bg-muted text-muted-foreground'
  }
}

export function SourcesSidebar({
  resources,
  highlight,
  selectedIndex = null,
  variant,
  open = true,
  onClose,
  onSelect,
}: {
  resources: TrackedResource[]
  highlight: SourceHighlight | null
  /** Currently open source in the center pane (1-based). */
  selectedIndex?: number | null
  variant: SourcesVariant
  open?: boolean
  onClose?: () => void
  onSelect?: (index: number) => void
}) {
  const closeRef = useRef<HTMLButtonElement>(null)
  const restoreFocusRef = useRef<HTMLElement | null>(null)
  const onCloseRef = useRef(onClose)

  useEffect(() => {
    onCloseRef.current = onClose
  }, [onClose])

  // Focus in/out depends only on open state so parent re-renders (new onClose) cannot yank focus.
  useLayoutEffect(() => {
    if (variant !== 'drawer' || !open) return
    const active = document.activeElement
    restoreFocusRef.current = active instanceof HTMLElement ? active : null
    closeRef.current?.focus()
    return () => {
      const restore = restoreFocusRef.current
      restoreFocusRef.current = null
      restore?.focus?.()
    }
  }, [variant, open])

  useEffect(() => {
    if (variant !== 'drawer' || !open) return
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') onCloseRef.current?.()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [variant, open])

  if (resources.length === 0) return null

  const panel = (
    <aside
      id={variant === 'drawer' ? 'sources-drawer' : 'sources-sidebar'}
      className={cn(
        'border-border bg-card flex h-full w-full min-w-0 flex-col',
        variant === 'dock' && 'border-l',
        variant === 'drawer' && 'shadow-xl',
      )}
      aria-label={t.sourcesPanelLabel}
      {...(variant === 'drawer'
        ? { role: 'dialog' as const, 'aria-modal': true as const }
        : {})}
    >
      <div className="border-border flex h-12 shrink-0 items-center justify-between gap-2 border-b px-3">
        <h2 className="text-foreground text-sm font-semibold">{t.sourcesHeading(resources.length)}</h2>
        {variant === 'drawer' && onClose && (
          <button
            ref={closeRef}
            type="button"
            onClick={onClose}
            className="text-muted-foreground hover:text-foreground focus-visible:ring-brand rounded-md p-1.5 transition-colors focus-visible:ring-2 focus-visible:outline-none"
            aria-label={t.closeSources}
          >
            <span aria-hidden>×</span>
          </button>
        )}
      </div>
      <ol className="divide-border min-h-0 flex-1 divide-y overflow-y-auto">
        {resources.map((resource, i) => {
          const index = i + 1
          const flash = highlight?.index === index
          const selected = selectedIndex === index
          const title = resource.title || resource.url
          const kind =
            resource.kind && resource.kind !== 'other' ? kindLabel(t.kinds, resource.kind) : null
          const body = (
            <>
              <span
                className={cn(
                  'mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-md text-xs font-semibold tabular-nums',
                  selected
                    ? 'bg-brand text-brand-foreground'
                    : 'bg-brand-soft text-brand-soft-foreground',
                )}
                aria-hidden
              >
                {index}
              </span>
              <span className="flex min-w-0 flex-1 flex-col gap-1">
                <span className="text-foreground line-clamp-2 text-sm leading-snug font-semibold" title={title}>
                  {title}
                </span>
                <span className="text-muted-foreground truncate text-xs">
                  {hostname(resource.url)}
                  {kind && (
                    <>
                      <span aria-hidden> · </span>
                      {kind}
                    </>
                  )}
                </span>
                <span
                  className={cn(
                    'inline-flex w-fit rounded-md px-1.5 py-0.5 text-[10px] font-semibold tracking-wide uppercase',
                    statusPillClass(resource.fetchStatus),
                  )}
                >
                  {t.fetchStatus[resource.fetchStatus]}
                </span>
              </span>
            </>
          )
          return (
            <li key={resource.url} id={sourceElementId(variant, index)} className="scroll-mt-4">
              <div
                className={cn(
                  'flex gap-2 border-l-[3px] border-transparent py-2.5 pr-3 pl-[calc(0.75rem-3px)] transition-colors',
                  selected && 'bg-brand-soft/70 border-brand',
                  !selected && flash && 'bg-brand-highlight',
                  onSelect && !selected && 'hover:bg-brand-highlight/60',
                )}
              >
                {onSelect ? (
                  <button
                    type="button"
                    aria-current={selected ? 'true' : undefined}
                    className="focus-visible:ring-brand flex min-w-0 flex-1 gap-3 rounded-md text-left focus-visible:ring-2 focus-visible:outline-none"
                    onClick={() => onSelect(index)}
                  >
                    {body}
                  </button>
                ) : (
                  <div className="flex min-w-0 flex-1 gap-3">{body}</div>
                )}
                <a
                  href={resource.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-muted-foreground hover:text-brand focus-visible:ring-brand mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-md text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:outline-none"
                  aria-label={`${title} — ${t.opensInNewTab}`}
                  onClick={(event) => event.stopPropagation()}
                >
                  <span aria-hidden>↗</span>
                  <span className="sr-only">{t.opensInNewTab}</span>
                </a>
              </div>
            </li>
          )
        })}
      </ol>
    </aside>
  )

  if (variant === 'dock') return panel

  if (!open) return null

  return (
    <div className="fixed inset-0 z-40 lg:hidden">
      <div
        className="absolute inset-0 bg-black/35"
        aria-hidden="true"
        onClick={onClose}
      />
      <div className="absolute inset-y-0 right-0 flex w-[min(100%,26.5rem)] max-w-full">{panel}</div>
    </div>
  )
}
