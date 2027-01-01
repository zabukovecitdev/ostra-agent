import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent as ReactKeyboardEvent,
} from 'react'
import { Check, ChevronDown, CircleAlert, PanelLeft, Search } from 'lucide-react'
import { toast } from 'sonner'

import { CodeBlocks } from '@/components/CodeBlocks'
import { SourceMarkdownViewer } from '@/components/SourceMarkdownViewer'
import { SourcesSidebar, sourceElementId } from '@/components/SourcesSidebar'
import { THREADS_SIDEBAR_ID, ThreadSearches, ThreadsSidebar } from '@/components/ThreadsSidebar'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Toaster } from '@/components/ui/sonner'
import { locale, t, type Locale } from '@/i18n'
import { nextSourceHighlight, type SourceHighlight } from '@/lib/highlight'
import { useResearch, type Answer, type CodeBlock, type ResearchState, type Step } from '@/lib/research'
import { savedRunState, useThreads, type ResearchRun } from '@/lib/threads'
import { cn } from '@/lib/utils'

const LOCALE_CODES = ['en', 'sl', 'de', 'es'] as const satisfies readonly Locale[]

/** True below the `lg` breakpoint where the sources panel is a drawer. */
export function isNarrowSourcesViewport(
  matchMedia: ((query: string) => MediaQueryList) | undefined =
    typeof window !== 'undefined' ? window.matchMedia?.bind(window) : undefined,
): boolean {
  if (typeof matchMedia !== 'function') return true
  try {
    return !matchMedia('(min-width: 1024px)').matches
  } catch {
    return true
  }
}

type GuideViewMode = 'one' | 'all'

/** Keeps 1-based source indexes that fall inside the current result list. */
export function validSourceIndexes(sources: number[], sourceCount: number): number[] {
  return sources.filter((index) => index >= 1 && index <= sourceCount)
}

// useLayoutEffect warns under renderToStaticMarkup. On the server, useEffect is enough
// because the highlight class only matters after the page is interactive in the browser.
const useIsomorphicLayoutEffect = typeof window !== 'undefined' ? useLayoutEffect : useEffect

export default function App() {
  const [topic, setTopic] = useState('')
  // Bumps only when a search starts, so Progress keeps local expand / highlight
  // state across running → done, and still remounts on a repeated search.
  const [searchKey, setSearchKey] = useState(0)
  const [highlight, setHighlight] = useState<SourceHighlight | null>(null)
  const [sourcesOpen, setSourcesOpen] = useState(false)
  const [selectedSource, setSelectedSource] = useState<number | null>(null)
  const { state, start, reset, show } = useResearch()
  const showRun = useCallback(
    (run: ResearchRun | null) => {
      setTopic('')
      setSearchKey((n) => n + 1)
      if (run) show(savedRunState(run))
      else reset()
    },
    [reset, show],
  )
  const { threads, current, shownRunId, open, remove, select, prepareSearch, showSaved, forgetCurrent } =
    useThreads(showRun)
  const idle = state.phase === 'idle'
  const running = state.phase === 'running'
  const resources = !idle && 'resources' in state ? state.resources : undefined
  const answer = !idle && 'answer' in state ? state.answer : undefined
  const pendingScrollRef = useRef<number | null>(null)
  const centerScrollRef = useRef<HTMLDivElement>(null)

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

  useEffect(() => {
    if (state.phase === 'error' && state.code === 'thread_not_found') forgetCurrent()
  }, [state, forgetCurrent])

  useEffect(() => {
    setHighlight(null)
    setSourcesOpen(false)
    setSelectedSource(null)
  }, [searchKey])

  useEffect(() => {
    if (highlight === null) return
    const timer = window.setTimeout(() => setHighlight(null), 1600)
    return () => window.clearTimeout(timer)
  }, [highlight])

  // Opening or switching sources should start the pane at the top of that page.
  useEffect(() => {
    if (selectedSource === null) return
    if (centerScrollRef.current) centerScrollRef.current.scrollTop = 0
  }, [selectedSource])

  useIsomorphicLayoutEffect(() => {
    const index = pendingScrollRef.current
    if (index === null) return
    const narrow = isNarrowSourcesViewport()
    const el = document.getElementById(sourceElementId(narrow ? 'drawer' : 'dock', index))
    if (!el) return
    pendingScrollRef.current = null
    el.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }, [highlight, sourcesOpen, resources])

  function beginSearch(value: string) {
    setSearchKey((n) => n + 1)
    prepareSearch()
    start(value, { id: current?.id, onSaved: showSaved })
  }

  function submit(e: FormEvent) {
    e.preventDefault()
    beginSearch(topic)
  }

  function searchTopic(next: string) {
    const value = next.trim()
    if (!value || running) return
    setTopic(value)
    beginSearch(value)
  }

  function goToSource(index: number) {
    pendingScrollRef.current = index
    setSelectedSource(index)
    setSourcesOpen(false)
    setHighlight((prev) => nextSourceHighlight(prev, index))
  }

  const closeSources = useCallback(() => setSourcesOpen(false), [])

  const resultFormat: 'guide' | 'summary' =
    answer?.format === 'guide' && answer.steps.length > 0 ? 'guide' : 'summary'
  const selectedResource =
    selectedSource !== null && resources && selectedSource >= 1 && selectedSource <= resources.length
      ? resources[selectedSource - 1]
      : undefined

  return (
    <div className="bg-background flex h-dvh flex-col overflow-hidden">
      <header className="border-border bg-card/80 flex h-12 shrink-0 items-center justify-between gap-3 border-b px-4 backdrop-blur-sm">
        <button
          type="button"
          popoverTarget={THREADS_SIDEBAR_ID}
          aria-label={t.threads.show}
          className="text-muted-foreground hover:text-foreground focus-visible:ring-brand -ml-1 rounded-md p-1.5 transition-colors focus-visible:ring-2 focus-visible:outline-none xl:hidden"
        >
          <PanelLeft className="size-5" aria-hidden />
        </button>
        <p className="text-foreground mr-auto min-w-0 truncate text-sm font-semibold tracking-tight">
          <span className="text-brand">{t.brandName}</span>
          <span className="text-muted-foreground mx-1.5 font-normal" aria-hidden>
            /
          </span>
          <span>{t.pageTitle}</span>
        </p>
        <div className="flex shrink-0 items-center gap-2">
          {resources && resources.length > 0 && (
            <button
              type="button"
              className="bg-brand-soft text-brand-soft-foreground hover:bg-brand hover:text-brand-foreground focus-visible:ring-brand rounded-full px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:ring-2 focus-visible:outline-none lg:hidden"
              aria-expanded={sourcesOpen}
              aria-controls="sources-drawer"
              onClick={() => setSourcesOpen(true)}
            >
              {t.sourcesHeading(resources.length)}
            </button>
          )}
          <LanguageSwitcher />
        </div>
      </header>

      <div className="flex min-h-0 w-full flex-1">
        <ThreadsSidebar
          threads={threads}
          currentId={current?.id}
          running={running}
          onOpen={open}
          onDelete={(id) => void remove(id)}
        />
        <main className="flex min-h-0 min-w-0 flex-1 flex-col">
          <h1 className="sr-only">{t.pageTitle}</h1>

          <div ref={centerScrollRef} className="min-h-0 flex-1 overflow-y-auto py-6">
            <div className="mx-auto w-full max-w-[45rem] px-4 sm:px-6">
              {current && (
                <ThreadSearches runs={current.runs} shownId={shownRunId} running={running} onSelect={select} />
              )}
              {idle ? (
                <p className="text-muted-foreground mx-auto max-w-md pt-[18vh] text-center text-sm text-balance">
                  {t.intro}
                </p>
              ) : (
                <Progress
                  key={searchKey}
                  state={state}
                  onSearchTopic={searchTopic}
                  onCite={goToSource}
                  selectedSource={selectedSource}
                  selectedResource={selectedResource}
                  resultFormat={resultFormat}
                  onBackFromSource={() => setSelectedSource(null)}
                />
              )}
            </div>
          </div>

          {!idle && (running || state.phase === 'error' || state.steps.length > 0) && (
            <div className="mx-auto w-full max-w-[45rem] px-4 sm:px-6">
              <StatusLogBar
                key={`status-${searchKey}`}
                state={state}
                onSearchTopic={running ? undefined : searchTopic}
              />
            </div>
          )}

          <form
            onSubmit={submit}
            className="border-border bg-background mx-auto w-full max-w-[45rem] shrink-0 border-t px-4 py-3 sm:px-6"
          >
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
          </form>
        </main>

        {resources && resources.length > 0 && (
          <div className="hidden h-full w-[26.5rem] shrink-0 lg:flex">
            <SourcesSidebar
              resources={resources}
              highlight={highlight}
              selectedIndex={selectedSource}
              variant="dock"
              onSelect={goToSource}
            />
          </div>
        )}
      </div>

      {resources && resources.length > 0 && (
        <SourcesSidebar
          resources={resources}
          highlight={highlight}
          selectedIndex={selectedSource}
          variant="drawer"
          open={sourcesOpen}
          onClose={closeSources}
          onSelect={goToSource}
        />
      )}

      <Toaster
        closeButton
        containerAriaLabel={t.notificationsLabel}
        toastOptions={{ closeButtonAriaLabel: t.closeToast }}
      />
    </div>
  )
}

function LanguageSwitcher() {
  function choose(next: Locale) {
    if (next === locale || typeof window === 'undefined') return
    const url = new URL(window.location.href)
    url.searchParams.set('lang', next)
    window.location.assign(url.toString())
  }

  return (
    <div role="group" aria-label={t.languageLabel} className="flex items-center gap-0.5">
      {LOCALE_CODES.map((code) => {
        const active = code === locale
        return (
          <button
            key={code}
            type="button"
            aria-pressed={active}
            onClick={() => choose(code)}
            className={cn(
              'focus-visible:ring-brand rounded-md px-2 py-1 text-xs font-medium transition-colors focus-visible:ring-2 focus-visible:outline-none',
              active
                ? 'bg-brand-soft text-brand-soft-foreground'
                : 'text-muted-foreground hover:text-foreground',
            )}
          >
            {t.languageNames[code]}
          </button>
        )
      })}
    </div>
  )
}

function Progress({
  state,
  onSearchTopic,
  onCite,
  selectedSource,
  selectedResource,
  resultFormat,
  onBackFromSource,
}: {
  state: Exclude<ResearchState, { phase: 'idle' }>
  onSearchTopic: (topic: string) => void
  onCite: (index: number) => void
  selectedSource: number | null
  selectedResource?: import('@/lib/research').TrackedResource
  resultFormat: 'guide' | 'summary'
  onBackFromSource: () => void
}) {
  const resources = 'resources' in state ? state.resources : undefined
  const answer = 'answer' in state ? state.answer : undefined
  const running = state.phase === 'running'
  // Kept above the source/guide swap so Back restores the same step and view mode.
  const [guideMode, setGuideMode] = useState<GuideViewMode>('one')
  const [guideStepIndex, setGuideStepIndex] = useState(0)

  return (
    <section className="flex w-full flex-col" aria-live="polite">
      {selectedSource !== null && selectedResource ? (
        <SourceMarkdownViewer
          key={selectedSource}
          index={selectedSource}
          resource={selectedResource}
          resultFormat={resultFormat}
          onBack={onBackFromSource}
        />
      ) : (
        <>
          <header className="mb-6">
            <p className="text-muted-foreground text-xs font-medium tracking-wide uppercase">{t.topicLabel}</p>
            <h2 className="text-foreground mt-1 text-xl font-semibold text-balance">{state.topic}</h2>
          </header>

          {answer && (
            <AnswerView
              answer={answer}
              sourceCount={resources?.length ?? 0}
              onCite={onCite}
              onSearchTopic={onSearchTopic}
              searchDisabled={running}
              guideMode={guideMode}
              guideStepIndex={guideStepIndex}
              onGuideModeChange={setGuideMode}
              onGuideStepIndexChange={setGuideStepIndex}
            />
          )}

          {state.phase === 'error' && (
            <div className="fade-up text-muted-foreground mt-8 flex items-start gap-3 text-sm">
              <CircleAlert className="text-destructive mt-0.5 size-4 shrink-0" aria-hidden />
              <p>
                <span className="text-foreground font-medium">{t.somethingWentWrong}</span>{' '}
                {t.errors[state.code].title}. {t.errors[state.code].description}
              </p>
            </div>
          )}
        </>
      )}
    </section>
  )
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
    case 'reading':
      return state.total ? t.stages.readingProgress(state.done, state.total) : t.stages.reading
    case 'writing':
      return t.stages.writing
  }
}

/**
 * Pinned single-line status bar with an expandable research log drawer above it.
 * `defaultExpanded` is for tests; production always starts collapsed.
 */
export function StatusLogBar({
  state,
  onSearchTopic,
  defaultExpanded = false,
}: {
  state: Exclude<ResearchState, { phase: 'idle' }>
  onSearchTopic?: (topic: string) => void
  defaultExpanded?: boolean
}) {
  const [expanded, setExpanded] = useState(defaultExpanded)
  const drawerId = 'research-log-drawer'
  const toggleRef = useRef<HTMLButtonElement>(null)
  const running = state.phase === 'running'
  const failed = state.phase === 'error'
  const steps = state.steps
  const resources = 'resources' in state ? state.resources : undefined
  const sourceCount = resources?.length ?? 0
  const latest = steps.length > 0 ? steps[steps.length - 1] : null

  useEffect(() => {
    if (!expanded) return
    function onKeyDown(event: KeyboardEvent) {
      if (event.key !== 'Escape') return
      const drawer = document.getElementById(drawerId)
      const focusInDrawer = Boolean(
        drawer &&
          document.activeElement instanceof Node &&
          drawer.contains(document.activeElement),
      )
      setExpanded(false)
      if (focusInDrawer) {
        requestAnimationFrame(() => toggleRef.current?.focus())
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [expanded])

  // Before the first step lands, the stage heading alone is enough — avoid duplicating it.
  const summaryLine = running
    ? (latest?.label ?? (steps.length === 0 ? null : stageLabel(state)))
    : failed
      ? t.errors[state.code].title
      : steps.length > 0
        ? t.runSummary(steps.length, sourceCount)
        : t.completedSteps(0)

  const toggleLabel = running
    ? t.logToggle(steps.length)
    : expanded
      ? t.hideLog
      : t.showLog

  return (
    <div className="relative shrink-0">
      <div
        id={drawerId}
        hidden={!expanded}
        className="border-border bg-card absolute inset-x-0 bottom-full z-20 mb-0 max-h-[min(40vh,22rem)] overflow-y-auto rounded-t-xl border border-b-0 shadow-[0_-8px_24px_-16px_rgb(0_0_0/0.18)]"
      >
        <div className="px-3 py-3">
          <Steps steps={steps} onSearchTopic={onSearchTopic} listId="research-steps" />
        </div>
      </div>

      <div
        className={cn(
          'border-border flex items-center gap-2 border-t px-2 py-2',
          failed ? 'bg-destructive/5' : 'bg-card',
        )}
        aria-label={t.statusBarLabel}
      >
        <button
          ref={toggleRef}
          type="button"
          className="hover:bg-muted/70 focus-visible:ring-brand flex min-w-0 flex-1 items-center gap-2.5 rounded-lg px-2 py-1.5 text-left transition-colors focus-visible:ring-2 focus-visible:outline-none"
          aria-expanded={expanded}
          aria-controls={drawerId}
          onClick={() => setExpanded((open) => !open)}
        >
          {running ? (
            <span className="status-spinner size-4 shrink-0 rounded-full" aria-hidden />
          ) : failed ? (
            <span className="bg-destructive/10 text-destructive flex size-5 shrink-0 items-center justify-center rounded-full">
              <CircleAlert className="size-3" aria-hidden />
            </span>
          ) : (
            <span className="bg-success-soft text-success-foreground flex size-5 shrink-0 items-center justify-center rounded-full">
              <Check className="size-3" strokeWidth={2.5} aria-hidden />
            </span>
          )}
          <span className="min-w-0 flex-1">
            {running && (
              <span
                role={summaryLine === null ? 'status' : undefined}
                className="text-brand block truncate text-xs font-medium"
              >
                {stageLabel(state)}
              </span>
            )}
            {failed && (
              <span className="text-destructive block truncate text-xs font-medium">{t.runFailed}</span>
            )}
            {summaryLine !== null && (
              <span
                role="status"
                className={cn(
                  'block truncate text-sm',
                  running || failed ? 'text-muted-foreground' : 'text-foreground',
                )}
              >
                {summaryLine}
              </span>
            )}
          </span>
          <span
            className={cn(
              'shrink-0 text-xs font-medium',
              failed ? 'text-destructive' : 'text-brand',
            )}
          >
            {toggleLabel}
          </span>
          <ChevronDown
            aria-hidden
            className={cn(
              'text-muted-foreground size-4 shrink-0 transition-transform duration-200',
              expanded && 'rotate-180',
            )}
          />
        </button>
      </div>
    </div>
  )
}

/** Chronological research log entries (and related-topic chips) for the drawer. */
export function Steps({
  steps,
  onSearchTopic,
  listId = 'research-steps',
}: {
  steps: Step[]
  onSearchTopic?: (topic: string) => void
  listId?: string
}) {
  if (!steps.length) {
    return <p className="text-muted-foreground px-1 text-sm">{t.completedSteps(0)}</p>
  }

  return (
    <ol id={listId} className="w-full space-y-2">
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
            <div className="pl-8">
              <TopicPills topics={step.tags} label={t.relatedTopicsLabel} onSearchTopic={onSearchTopic} />
            </div>
          )}
        </li>
      ))}
    </ol>
  )
}

function AnswerView({
  answer,
  sourceCount,
  onCite,
  onSearchTopic,
  searchDisabled,
  guideMode,
  guideStepIndex,
  onGuideModeChange,
  onGuideStepIndexChange,
}: {
  answer: Answer
  sourceCount: number
  onCite: (index: number) => void
  onSearchTopic: (topic: string) => void
  searchDisabled: boolean
  guideMode: GuideViewMode
  guideStepIndex: number
  onGuideModeChange: (mode: GuideViewMode) => void
  onGuideStepIndexChange: (index: number) => void
}) {
  const showGuide = answer.format === 'guide' && answer.steps.length > 0

  return (
    <article className="fade-up mt-10 w-full space-y-6">
      {showGuide ? (
        <GuideView
          overview={answer.overview}
          steps={answer.steps}
          nextTopics={answer.next_topics}
          sourceCount={sourceCount}
          onCite={onCite}
          onSearchTopic={onSearchTopic}
          searchDisabled={searchDisabled}
          mode={guideMode}
          stepIndex={guideStepIndex}
          onModeChange={onGuideModeChange}
          onStepIndexChange={onGuideStepIndexChange}
        />
      ) : (
        <>
          <SummaryCard
            text={answer.overview.text}
            sources={answer.overview.sources}
            code={answer.overview.code}
            sourceCount={sourceCount}
            onCite={onCite}
          />
          {answer.next_topics.length > 0 && (
            <TopicPills
              topics={answer.next_topics}
              label={t.nextTopicsLabel}
              onSearchTopic={onSearchTopic}
              disabled={searchDisabled}
              heading
              variant="brand"
            />
          )}
        </>
      )}
    </article>
  )
}

/** Clamps a guide step index into the valid range. */
export function clampGuideStep(index: number, total: number): number {
  if (total <= 0) return 0
  return Math.max(0, Math.min(total - 1, index))
}

/**
 * Arrow-key step delta for one-step guide navigation.
 * Ignores modified keys so Alt/Ctrl/Meta+Arrow keep browser behaviour.
 */
export function guideArrowDelta(
  key: string,
  {
    mode,
    altKey,
    ctrlKey,
    metaKey,
  }: {
    mode: GuideViewMode
    altKey: boolean
    ctrlKey: boolean
    metaKey: boolean
  },
): -1 | 0 | 1 {
  if (mode !== 'one' || altKey || ctrlKey || metaKey) return 0
  if (key === 'ArrowLeft') return -1
  if (key === 'ArrowRight') return 1
  return 0
}

/** Guide with one-step navigation (default) or stacked all-steps view. */
export function GuideView({
  overview,
  steps,
  nextTopics,
  sourceCount,
  onCite,
  onSearchTopic,
  searchDisabled,
  defaultMode = 'one',
  defaultStepIndex = 0,
  mode: modeProp,
  stepIndex: stepIndexProp,
  onModeChange,
  onStepIndexChange,
}: {
  overview: Answer['overview']
  steps: Answer['steps']
  nextTopics: string[]
  sourceCount: number
  onCite: (index: number) => void
  onSearchTopic: (topic: string) => void
  searchDisabled: boolean
  /** For tests; production always starts in one-step view. */
  defaultMode?: GuideViewMode
  /** For tests; production always starts at step 1. */
  defaultStepIndex?: number
  /** Controlled mode from a parent that survives the source-viewer swap. */
  mode?: GuideViewMode
  stepIndex?: number
  onModeChange?: (mode: GuideViewMode) => void
  onStepIndexChange?: (index: number) => void
}) {
  const [modeState, setModeState] = useState<GuideViewMode>(defaultMode)
  const [stepState, setStepState] = useState(() => clampGuideStep(defaultStepIndex, steps.length))
  const mode = modeProp ?? modeState
  const setMode = onModeChange ?? setModeState
  const stepIndex = stepIndexProp ?? stepState
  const setStepIndex = onStepIndexChange ?? setStepState
  const total = steps.length
  const current = clampGuideStep(stepIndex, total)
  const showNextTopics = mode === 'all' || current === total - 1

  function goTo(index: number) {
    setStepIndex(clampGuideStep(index, total))
  }

  function onGuideKeyDown(event: ReactKeyboardEvent<HTMLDivElement>) {
    const target = event.target
    if (target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement) return
    const delta = guideArrowDelta(event.key, {
      mode,
      altKey: event.altKey,
      ctrlKey: event.ctrlKey,
      metaKey: event.metaKey,
    })
    if (delta === 0) return
    event.preventDefault()
    goTo(current + delta)
  }

  return (
    // No tabIndex on the wrapper: focus stays on real controls; arrow keys bubble from them.
    <div className="space-y-6" onKeyDown={onGuideKeyDown}>
      <p className="text-foreground text-base leading-relaxed text-pretty">
        {overview.text}
        <Citations sources={validSourceIndexes(overview.sources, sourceCount)} onCite={onCite} />
      </p>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div role="group" aria-label={t.guideViewLabel} className="bg-muted inline-flex rounded-lg p-1">
          <button
            type="button"
            aria-pressed={mode === 'one'}
            className={cn(
              'focus-visible:ring-brand rounded-md px-3 py-1.5 text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:outline-none',
              mode === 'one'
                ? 'bg-card text-foreground shadow-sm'
                : 'text-muted-foreground hover:text-foreground',
            )}
            onClick={() => setMode('one')}
          >
            {t.oneStep}
          </button>
          <button
            type="button"
            aria-pressed={mode === 'all'}
            className={cn(
              'focus-visible:ring-brand rounded-md px-3 py-1.5 text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:outline-none',
              mode === 'all'
                ? 'bg-card text-foreground shadow-sm'
                : 'text-muted-foreground hover:text-foreground',
            )}
            onClick={() => setMode('all')}
          >
            {t.allSteps}
          </button>
        </div>
        {/* Section already has aria-live; avoid a nested live region that double-announces. */}
        <p className="text-brand text-sm font-medium">
          {mode === 'one' ? t.stepOf(current + 1, total) : t.stepsCount(total)}
        </p>
      </div>

      {mode === 'one' ? (
        <>
          <GuideStepCard step={steps[current]} index={current + 1} sourceCount={sourceCount} onCite={onCite} />
          <GuideStepNav current={current} total={total} onGoTo={goTo} />
        </>
      ) : (
        <ol className="space-y-4">
          {steps.map((step, i) => (
            <li key={`${step.title}-${i}`}>
              <GuideStepCard step={step} index={i + 1} sourceCount={sourceCount} onCite={onCite} />
            </li>
          ))}
        </ol>
      )}

      {showNextTopics && nextTopics.length > 0 && (
        <TopicPills
          topics={nextTopics}
          label={t.nextTopicsLabel}
          onSearchTopic={onSearchTopic}
          disabled={searchDisabled}
          heading
          variant="brand"
        />
      )}
    </div>
  )
}

type GuideNavButton = 'prev' | 'next'

function GuideStepNav({
  current,
  total,
  onGoTo,
}: {
  current: number
  total: number
  onGoTo: (index: number) => void
}) {
  const prevRef = useRef<HTMLButtonElement>(null)
  const nextRef = useRef<HTMLButtonElement>(null)
  const activeDotRef = useRef<HTMLButtonElement>(null)
  // Remembers which nav control the user just activated (click, Enter/Space, or arrow
  // while that button is focused). Chrome may move focus to <body> after disable.
  const activatedNavRef = useRef<GuideNavButton | null>(null)

  function activate(which: GuideNavButton, index: number) {
    activatedNavRef.current = which
    onGoTo(index)
  }

  function goToDot(index: number) {
    // Dot clicks are not Previous/Next activations; never hand off from a stale mark.
    activatedNavRef.current = null
    onGoTo(index)
  }

  function markActivated(which: GuideNavButton) {
    return (event: ReactKeyboardEvent<HTMLButtonElement>) => {
      // Only unmodified arrows that actually change the step. Alt/Ctrl/Meta and
      // no-op arrows (e.g. ArrowLeft on step 1) must not leave a stale mark.
      const delta = guideArrowDelta(event.key, {
        mode: 'one',
        altKey: event.altKey,
        ctrlKey: event.ctrlKey,
        metaKey: event.metaKey,
      })
      if (delta === 0) return
      if (clampGuideStep(current + delta, total) === current) return
      activatedNavRef.current = which
    }
  }

  function handoffFromDisabledNav(which: GuideNavButton) {
    const activated = which === 'next' ? nextRef.current : prevRef.current
    if (!activated?.disabled) return false

    const focused = document.activeElement
    const onActivated = focused === activated
    const onBody = focused === document.body || focused === document.documentElement
    // Leave focus alone if the user already moved somewhere else in the page.
    if (!onActivated && !onBody) return false

    if (which === 'next' && prevRef.current && !prevRef.current.disabled) {
      prevRef.current.focus()
      return true
    }
    if (which === 'prev' && nextRef.current && !nextRef.current.disabled) {
      nextRef.current.focus()
      return true
    }
    activeDotRef.current?.focus()
    return true
  }

  // Layout runs before paint; rAF + timeout cover Chrome moving focus to <body> after disable.
  useIsomorphicLayoutEffect(() => {
    const which = activatedNavRef.current
    if (!which) return
    activatedNavRef.current = null

    handoffFromDisabledNav(which)
    const frame = window.requestAnimationFrame(() => handoffFromDisabledNav(which))
    const timer = window.setTimeout(() => handoffFromDisabledNav(which), 0)
    return () => {
      window.cancelAnimationFrame(frame)
      window.clearTimeout(timer)
    }
  }, [current])

  return (
    <div className="flex items-center justify-between gap-3">
      <button
        ref={prevRef}
        type="button"
        disabled={current === 0}
        onClick={() => activate('prev', current - 1)}
        onKeyDown={markActivated('prev')}
        className="border-border bg-card text-foreground hover:bg-muted focus-visible:ring-brand rounded-full border px-3.5 py-2 text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-40"
      >
        {t.previousStep}
      </button>
      <div className="flex items-center gap-0.5" role="group" aria-label={t.stepsCount(total)}>
        {Array.from({ length: total }, (_, i) => {
          const active = i === current
          const done = i < current
          return (
            <button
              key={i}
              ref={active ? activeDotRef : undefined}
              type="button"
              aria-label={t.goToStep(i + 1)}
              aria-current={active ? 'step' : undefined}
              onClick={() => goToDot(i)}
              className="focus-visible:ring-brand flex size-6 items-center justify-center rounded-full focus-visible:ring-2 focus-visible:outline-none"
            >
              <span
                aria-hidden
                className={cn(
                  'rounded-full transition-all',
                  active
                    ? 'bg-brand h-2.5 w-6'
                    : done
                      ? 'bg-step-dot-done size-2.5'
                      : 'bg-step-dot-todo size-2.5',
                )}
              />
            </button>
          )
        })}
      </div>
      <button
        ref={nextRef}
        type="button"
        disabled={current === total - 1}
        onClick={() => activate('next', current + 1)}
        onKeyDown={markActivated('next')}
        className="bg-brand text-brand-foreground hover:bg-brand/90 focus-visible:ring-brand rounded-full px-3.5 py-2 text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-40"
      >
        {t.nextStep}
      </button>
    </div>
  )
}

/** White card with an indigo top edge for a short summary answer. */
function SummaryCard({
  text,
  sources,
  code,
  sourceCount,
  onCite,
}: {
  text: string
  sources: number[]
  code?: CodeBlock[]
  sourceCount: number
  onCite: (index: number) => void
}) {
  return (
    <div className="border-border bg-card border-t-brand shadow-[0_1px_2px_rgb(0_0_0/0.04),0_10px_28px_-18px_rgb(0_0_0/0.18)] space-y-3 rounded-xl border border-t-[3px] px-5 py-5">
      <p className="text-foreground text-base leading-relaxed text-pretty">
        {text}
        <Citations sources={validSourceIndexes(sources, sourceCount)} onCite={onCite} />
      </p>
      <CodeBlocks blocks={code} />
    </div>
  )
}

/** One guide step as a coloured card: badge, title, practice box, and source pills. */
export function GuideStepCard({
  step,
  index,
  sourceCount,
  onCite,
}: {
  step: Answer['steps'][number]
  index: number
  sourceCount: number
  onCite: (index: number) => void
}) {
  const stepSources = validSourceIndexes(step.sources, sourceCount)

  return (
    <div className="border-border bg-card border-t-brand shadow-[0_1px_2px_rgb(0_0_0/0.04),0_10px_28px_-18px_rgb(0_0_0/0.18)] space-y-3 rounded-xl border border-t-[3px] px-5 py-5">
      {/* Badge + title share one header row; body content spans the full card width. */}
      <div className="flex items-center gap-3">
        <span
          className="bg-brand text-brand-foreground flex size-10 shrink-0 items-center justify-center rounded-[12px] text-sm font-semibold tabular-nums"
          aria-hidden
        >
          {index}
        </span>
        <h2 className="text-foreground text-lg leading-snug font-semibold">{step.title}</h2>
      </div>
      <p className="text-foreground/85 text-sm leading-relaxed text-pretty">{step.explanation}</p>
      <CodeBlocks blocks={step.code} />
      {step.try_this && (
        <div className="bg-practice border-practice-border border-l-practice-accent rounded-[12px] border border-l-4 px-3.5 py-3">
          <p className="text-practice-foreground mb-1.5 text-[11px] font-semibold tracking-wide uppercase">
            {t.tryThisLabel}
          </p>
          <p className="text-foreground/80 text-sm leading-relaxed text-pretty">{step.try_this}</p>
        </div>
      )}
      {stepSources.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 pt-1">
          <span className="text-muted-foreground text-sm">{t.sourcesLabel}:</span>
          <Citations sources={stepSources} onCite={onCite} className="ml-0" />
        </div>
      )}
    </div>
  )
}

/** Inline indigo citation pills. Numbers only; the accessible name keeps "Go to source N". */
export function Citations({
  sources,
  onCite,
  className,
}: {
  /** Already validated 1-based indexes (see validSourceIndexes). */
  sources: number[]
  onCite: (index: number) => void
  className?: string
}) {
  if (!sources.length) return null
  return (
    <span className={cn('ml-1.5 inline-flex flex-wrap items-baseline gap-1 align-baseline', className)}>
      {sources.map((index) => (
        <button
          key={index}
          type="button"
          onClick={() => onCite(index)}
          className="bg-brand-soft text-brand-soft-foreground hover:bg-brand hover:text-brand-foreground focus-visible:ring-brand inline-flex h-5 min-w-5 items-center justify-center rounded-[6px] px-1.5 text-[11px] font-semibold tabular-nums transition-colors focus-visible:ring-2 focus-visible:outline-none"
          aria-label={t.citationLabel(index)}
        >
          {index}
        </button>
      ))}
    </span>
  )
}

function TopicPills({
  topics,
  label,
  onSearchTopic,
  disabled = false,
  heading = false,
  variant = 'default',
}: {
  topics: string[]
  label: string
  onSearchTopic?: (topic: string) => void
  disabled?: boolean
  heading?: boolean
  variant?: 'default' | 'brand'
}) {
  const pillClass =
    variant === 'brand'
      ? 'bg-brand-soft text-brand-soft-foreground hover:bg-brand hover:text-brand-foreground focus-visible:ring-brand'
      : 'bg-secondary text-secondary-foreground hover:bg-accent focus-visible:ring-ring'

  return (
    <div className={cn(heading && 'space-y-2')}>
      {heading && (
        <p className="text-muted-foreground text-xs font-medium tracking-wide uppercase">{label}</p>
      )}
      <ul className={cn('mb-1 flex flex-wrap gap-1.5 pl-0', !heading && 'mt-2')} aria-label={label}>
        {topics.map((topic) => (
          <li key={topic}>
            {onSearchTopic ? (
              <button
                type="button"
                disabled={disabled}
                onClick={() => onSearchTopic(topic)}
                className={cn(
                  'rounded-full px-2.5 py-0.5 text-xs transition-colors focus-visible:ring-2 focus-visible:outline-none disabled:pointer-events-none disabled:opacity-60',
                  pillClass,
                )}
                aria-label={t.searchTopic(topic)}
              >
                {topic}
              </button>
            ) : (
              <span className={cn('rounded-full px-2.5 py-0.5 text-xs', pillClass)}>{topic}</span>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}

