import { useEffect, useRef, useState } from 'react'

import { kindLabel, t } from '@/i18n'
import { SafeMarkdown, isSafeHref } from '@/lib/markdown'
import type { TrackedResource } from '@/lib/research'
import { cn } from '@/lib/utils'

function hostname(url: string) {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}

function byteSizeLabel(markdown: string): string {
  const bytes = new TextEncoder().encode(markdown).length
  if (bytes < 1024) return `${bytes} B`
  return `${(bytes / 1024).toFixed(1)} KB`
}

function statusPillClass(status: TrackedResource['fetchStatus']): string {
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

export function SourceMarkdownViewer({
  index,
  resource,
  resultFormat,
  onBack,
}: {
  index: number
  resource: TrackedResource
  resultFormat: 'guide' | 'summary'
  onBack: () => void
}) {
  const [copied, setCopied] = useState(false)
  const copiedTimerRef = useRef<number | null>(null)
  const title = resource.title || resource.url
  const kind =
    resource.kind && resource.kind !== 'other' ? kindLabel(t.kinds, resource.kind) : null
  const hasMarkdown = Boolean(resource.markdown?.trim())
  const canCopy = resource.fetchStatus === 'read' && hasMarkdown
  const openOriginalSafe = isSafeHref(resource.url)

  useEffect(() => {
    return () => {
      if (copiedTimerRef.current !== null) {
        window.clearTimeout(copiedTimerRef.current)
      }
    }
  }, [])

  async function copyMarkdown() {
    if (!canCopy || typeof navigator === 'undefined' || !navigator.clipboard?.writeText) return
    try {
      await navigator.clipboard.writeText(resource.markdown)
    } catch {
      return
    }
    setCopied(true)
    if (copiedTimerRef.current !== null) window.clearTimeout(copiedTimerRef.current)
    copiedTimerRef.current = window.setTimeout(() => {
      copiedTimerRef.current = null
      setCopied(false)
    }, 1500)
  }

  return (
    <article className="fade-up flex w-full flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <button
          type="button"
          onClick={onBack}
          className="text-brand hover:text-brand/80 focus-visible:ring-brand rounded-md text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:outline-none"
        >
          <span aria-hidden="true">←</span> {resultFormat === 'summary' ? t.backToSummary : t.backToGuide}
        </button>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={!canCopy}
            onClick={() => void copyMarkdown()}
            className="border-border bg-card text-foreground hover:bg-muted focus-visible:ring-brand rounded-full border px-3 py-1.5 text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-40"
          >
            {copied ? t.copied : t.copyMarkdown}
          </button>
          {openOriginalSafe ? (
            <a
              href={resource.url}
              target="_blank"
              rel="noopener noreferrer"
              className="bg-brand text-brand-foreground hover:bg-brand/90 focus-visible:ring-brand rounded-full px-3 py-1.5 text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:outline-none"
            >
              {t.openOriginal} <span aria-hidden="true">↗</span>{' '}
              <span className="sr-only">{t.opensInNewTab}</span>
            </a>
          ) : null}
        </div>
      </div>

      <div className="border-border bg-card space-y-3 rounded-xl border px-4 py-4">
        <div className="flex items-start gap-3">
          <span
            className="bg-brand text-brand-foreground flex size-10 shrink-0 items-center justify-center rounded-[12px] text-sm font-semibold tabular-nums"
            aria-hidden
          >
            {index}
          </span>
          <div className="min-w-0 flex-1 space-y-1">
            <h2 className="text-foreground text-lg leading-snug font-semibold break-words">{title}</h2>
            <p className="text-muted-foreground truncate text-xs">{resource.url}</p>
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <span
                className={cn(
                  'inline-flex w-fit rounded-md px-1.5 py-0.5 text-[10px] font-semibold tracking-wide uppercase',
                  statusPillClass(resource.fetchStatus),
                )}
              >
                {t.fetchStatus[resource.fetchStatus]}
                {resource.fetchStatus === 'read' && hasMarkdown
                  ? ` · ${byteSizeLabel(resource.markdown)}`
                  : ''}
              </span>
              <span className="text-muted-foreground text-xs">
                {hostname(resource.url)}
                {kind && (
                  <>
                    <span aria-hidden> · </span>
                    {kind}
                  </>
                )}
              </span>
            </div>
          </div>
        </div>
      </div>

      <div className="min-w-0">
        {resource.fetchStatus === 'read' && hasMarkdown ? (
          <SafeMarkdown markdown={resource.markdown} />
        ) : resource.fetchStatus === 'read' ? (
          <p className="text-muted-foreground text-sm">{t.sourceEmptyMarkdown}</p>
        ) : resource.fetchStatus === 'failed' ? (
          <div className="border-destructive/30 bg-destructive/5 space-y-2 rounded-xl border px-4 py-4 text-sm">
            <p className="text-destructive font-medium">{t.sourceFailedTitle}</p>
            <p className="text-foreground/80 [overflow-wrap:anywhere]">{resource.error || t.sourceFailedFallback}</p>
          </div>
        ) : resource.fetchStatus === 'skipped_video' ? (
          <p className="text-muted-foreground text-sm">{t.sourceSkippedVideo}</p>
        ) : resource.fetchStatus === 'not_fetched' ? (
          <p className="text-muted-foreground text-sm">{t.sourceNotFetched}</p>
        ) : (
          <div className="text-muted-foreground flex items-center gap-2 text-sm">
            <span className="status-spinner size-4 rounded-full" aria-hidden />
            <span>{t.sourceReading}</span>
          </div>
        )}
      </div>
    </article>
  )
}
