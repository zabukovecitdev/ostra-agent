import { useEffect, useState, type FormEvent } from 'react'
import { ArrowUpRight, Check, CircleAlert, Search } from 'lucide-react'
import { toast } from 'sonner'
import { ThinkingOrb, type OrbState } from 'thinking-orbs'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Toaster } from '@/components/ui/sonner'
import { kindLabel, t } from '@/i18n'
import { useResearch, type Resource, type ResearchState, type Stage, type Step } from '@/lib/research'
import { cn } from '@/lib/utils'

export default function App() {
  const [topic, setTopic] = useState('')
  const { state, start } = useResearch()
  const idle = state.phase === 'idle'
  const running = state.phase === 'running'

  // A failed run shows a toast that says what went wrong and what to check.
  // The fixed id keeps one toast on screen, even when the error repeats.
  useEffect(() => {
    if (state.phase !== 'error') {
      toast.dismiss('research-error')
      return
    }
    const { title, description } = t.errors[state.code]
    toast.error(title, { id: 'research-error', description, duration: 10_000 })
  }, [state])

  function submit(e: FormEvent) {
    e.preventDefault()
    start(topic)
  }

  return (
    <main className="min-h-dvh px-6 pb-24">
      {/* Shrinks once a search starts, so the form glides up to make room. */}
      <div
        aria-hidden
        className="transition-[height] duration-700 ease-[cubic-bezier(0.22,1,0.36,1)]"
        style={{ height: idle ? '30vh' : '10vh' }}
      />

      <div className="mx-auto flex w-full max-w-xl flex-col items-center">
        <form onSubmit={submit} className="fade-up flex w-full flex-col items-center">
          <label htmlFor="topic" className="sr-only">
            {t.topicLabel}
          </label>
          <div className="relative w-full">
            <Search
              aria-hidden
              className="text-muted-foreground pointer-events-none absolute top-1/2 left-5 size-5 -translate-y-1/2"
            />
            <Input
              id="topic"
              autoFocus
              autoComplete="off"
              maxLength={300}
              value={topic}
              disabled={running}
              onChange={(e) => setTopic(e.target.value)}
              placeholder={t.placeholder}
              className="bg-card focus-visible:ring-ring/25 h-14 rounded-full pr-30 pl-13 text-base shadow-[0_1px_2px_rgb(0_0_0/0.04),0_8px_24px_-12px_rgb(0_0_0/0.12)] focus-visible:ring-4 disabled:opacity-60 md:text-base"
            />
            <Button
              type="submit"
              disabled={running || !topic.trim()}
              className="absolute top-1/2 right-2 h-10 -translate-y-1/2 rounded-full px-5"
            >
              {running ? t.searching : t.search}
            </Button>
          </div>
          {/* Collapses once a search starts. */}
          <div
            className={cn(
              'grid w-full transition-all duration-500 ease-[cubic-bezier(0.22,1,0.36,1)]',
              idle ? 'mt-5 grid-rows-[1fr] opacity-100' : 'mt-0 grid-rows-[0fr] opacity-0',
            )}
            aria-hidden={!idle}
          >
            <p className="text-muted-foreground overflow-hidden text-center text-sm text-balance">
              {t.intro}
            </p>
          </div>
        </form>

        {!idle && <Progress key={state.topic} state={state} />}
      </div>
      <Toaster
        closeButton
        containerAriaLabel={t.notificationsLabel}
        toastOptions={{ closeButtonAriaLabel: t.closeToast }}
      />
    </main>
  )
}

function Progress({ state }: { state: Exclude<ResearchState, { phase: 'idle' }> }) {
  return (
    <section className="mt-14 flex w-full flex-col items-center" aria-live="polite">
      {state.phase === 'running' && (
        <div className="fade-up flex flex-col items-center gap-6 py-4">
          <div role="status">
            <ThinkingOrb state={orbStates[state.stage]} size={64} aria-label={stageLabel(state)} />
          </div>
          <p key={state.stage} className="fade-up text-muted-foreground text-sm">
            {stageLabel(state)}
          </p>
        </div>
      )}

      <Steps steps={state.steps} compact={state.phase === 'done'} />

      {state.phase === 'done' && <Results resources={state.resources} />}

      {state.phase === 'error' && (
        <div className="fade-up text-muted-foreground mt-8 flex items-start gap-3 text-sm">
          <CircleAlert className="text-destructive mt-0.5 size-4 shrink-0" aria-hidden />
          <p>
            <span className="text-foreground font-medium">{t.somethingWentWrong}</span> {t.errors[state.code].title}.{' '}
            {t.errors[state.code].description}
          </p>
        </div>
      )}
    </section>
  )
}

// Each stage of the agent gets its own orb animation.
const orbStates: Record<Stage, OrbState> = {
  exploring: 'composing',
  planning: 'composing',
  searching: 'searching',
  ranking: 'solving',
}

function stageLabel(state: Extract<ResearchState, { phase: 'running' }>) {
  switch (state.stage) {
    case 'exploring':
      return t.stages.exploring
    case 'planning':
      return t.stages.planning
    case 'searching':
      return state.total ? t.stages.searchingProgress(state.done, state.total) : t.stages.searching
    case 'ranking':
      return t.stages.ranking
  }
}

function Steps({ steps, compact }: { steps: Step[]; compact: boolean }) {
  if (!steps.length) return null
  return (
    <ol className={cn('mt-6 w-full space-y-2 transition-opacity duration-500', compact && 'opacity-60')}>
      {steps.map((step) => (
        <li key={step.id} className="fade-up text-muted-foreground text-sm">
          <div className="flex items-center gap-3">
            <span className="bg-secondary text-foreground/70 flex size-5 shrink-0 items-center justify-center rounded-full">
              <Check className="size-3" strokeWidth={2.5} aria-hidden />
            </span>
            <span className="truncate">{step.label}</span>
            {step.detail && (
              <span className="text-muted-foreground/70 ml-auto shrink-0 tabular-nums">{step.detail}</span>
            )}
          </div>
          {step.tags && (
            <ul className="mt-2 mb-1 flex flex-wrap gap-1.5 pl-8" aria-label={t.relatedTopicsLabel}>
              {step.tags.map((tag) => (
                <li key={tag} className="bg-secondary text-secondary-foreground rounded-full px-2.5 py-0.5 text-xs">
                  {tag}
                </li>
              ))}
            </ul>
          )}
        </li>
      ))}
    </ol>
  )
}

function Results({ resources }: { resources: Resource[] }) {
  return (
    <ul className="mt-10 w-full space-y-1">
      {resources.map((r, i) => (
        <li key={r.url} className="fade-up" style={{ animationDelay: `${150 + i * 70}ms` }}>
          <a
            href={r.url}
            target="_blank"
            rel="noopener noreferrer"
            className="group hover:bg-card -mx-4 flex flex-col gap-1 rounded-xl px-4 py-3 transition-colors hover:shadow-[0_1px_2px_rgb(0_0_0/0.04),0_8px_24px_-16px_rgb(0_0_0/0.15)]"
          >
            <span className="flex items-start gap-2 font-medium">
              <span className="group-hover:underline group-hover:decoration-foreground/30 underline-offset-4">
                {r.title || r.url}
              </span>
              <ArrowUpRight
                aria-hidden
                className="text-muted-foreground mt-0.5 size-4 shrink-0 opacity-0 transition-opacity group-hover:opacity-100"
              />
              <span className="sr-only">{t.opensInNewTab}</span>
            </span>
            <span className="text-muted-foreground flex items-center gap-2 text-xs">
              <span className="truncate">{hostname(r.url)}</span>
              {r.kind && r.kind !== 'other' && (
                <>
                  <span aria-hidden>·</span>
                  <span className="shrink-0">{kindLabel(t.kinds, r.kind)}</span>
                </>
              )}
            </span>
            {r.reason && <span className="text-muted-foreground line-clamp-2 text-sm">{r.reason}</span>}
          </a>
        </li>
      ))}
    </ul>
  )
}

function hostname(url: string) {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}
