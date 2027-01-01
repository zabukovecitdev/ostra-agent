import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { t } from '@/i18n'
import { trackResources, type Answer, type ResearchState, type Resource } from '@/lib/research'
import { SourcesSidebar, sourceElementId } from '@/components/SourcesSidebar'

const useResearchMock = vi.fn()

vi.mock('@/lib/research', async () => {
  const actual = await vi.importActual<typeof import('./lib/research')>('./lib/research')
  return {
    ...actual,
    useResearch: (...args: unknown[]) => useResearchMock(...args),
  }
})

import App, {
  GuideStepCard,
  GuideView,
  StatusLogBar,
  Steps,
  clampGuideStep,
  guideArrowDelta,
  isNarrowSourcesViewport,
} from './App'

beforeEach(() => {
  window.history.replaceState(null, '', '/')
  vi.stubGlobal('fetch', vi.fn(async () => Response.json([])))
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const resourceBase: Resource = {
  url: 'https://example.com/docs',
  title: 'Docs',
  kind: 'documentation',
  reason: 'Official docs',
}

const resource = trackResources([resourceBase])[0]!

function manyResources(count: number) {
  return trackResources(
    Array.from({ length: count }, (_, i) => ({
      url: `https://example.com/page-${i + 1}`,
      title:
        i === 2
          ? 'Long title with 非同期ランタイム detail that should clamp to two lines in the compact list'
          : `Source ${i + 1}`,
      kind: 'documentation' as const,
      reason: `Reason for source ${i + 1} should stay out of the compact row`,
    })),
  )
}

const finishedSteps = [
  {
    id: 'topics',
    label: 'Found 3 related topics',
    tags: ['Futures', 'Tokio', 'Async I/O'],
  },
  {
    id: 'plan',
    label: 'Planned 8 searches',
  },
  {
    id: 'search-1',
    label: 'Searched “learn rust async”',
    detail: '3 results',
  },
  {
    id: 'read-1',
    label: 'Read tokio.rs',
    detail: 'ok',
  },
]

const guide: Answer = {
  format: 'guide',
  overview: { text: 'Start here.', sources: [1, 99] },
  steps: [
    {
      title: 'Learn basics',
      explanation: 'Read the intro.',
      try_this: '',
      sources: [1, 5],
    },
    {
      title: 'Define Asynchronous Functions',
      explanation: 'Use async fn.',
      try_this: 'Write a small async fn.',
      sources: [2],
    },
  ],
  next_topics: ['Tokio'],
}

const summary: Answer = {
  format: 'summary',
  overview: { text: 'Tokio is an async runtime.', sources: [1] },
  steps: [],
  next_topics: ['Futures'],
}

function mockState(state: ResearchState) {
  useResearchMock.mockReturnValue({
    state,
    start: vi.fn(),
    reset: vi.fn(),
  })
}

function renderApp() {
  return renderToStaticMarkup(createElement(App))
}

describe('App static markup', () => {
  beforeEach(() => {
    useResearchMock.mockReset()
  })

  it('renders a page h1 and a Sources h2 after it for a finished guide', () => {
    mockState({
      phase: 'done',
      topic: 'rust async',
      steps: [],
      resources: [resource],
      answer: guide,
    })
    const html = renderApp()
    const h1 = html.indexOf('<h1')
    const h2 = html.indexOf('<h2')
    expect(h1).toBeGreaterThanOrEqual(0)
    expect(h2).toBeGreaterThan(h1)
    expect(html).toContain(`>${t.pageTitle}</h1>`)
    expect(html).toContain(t.brandName)
    expect(html).toContain(`aria-label="${t.languageLabel}"`)
    expect(html).toContain(`>${t.sourcesHeading(1)}</h2>`)
    expect(html).toContain('Learn basics')
    expect(html).toContain('Start here.')
    expect(html).toContain(t.oneStep)
    expect(html).toContain(t.allSteps)
    expect(html).toContain(t.stepOf(1, 2))
    expect(html).toContain(t.previousStep)
    expect(html).toContain(t.nextStep)
    // One-step default: first card only; next topics wait until the last step.
    expect(html).not.toContain('Define Asynchronous Functions')
    expect(html).not.toContain(`>${t.nextTopicsLabel}</p>`)
    expect(html).toContain(`>${t.sourcesLabel}:</span>`)
    // Step titles are h2 under the page h1; Sources stays a sibling h2 (no skipped level).
    expect(html).toContain('<h2 class="text-foreground text-lg')
    expect(html).not.toMatch(/<h3/)
    // Inline citation pills show the number only; out-of-range indexes stay hidden.
    expect(html).toContain(`aria-label="${t.citationLabel(1)}"`)
    expect(html).toMatch(new RegExp(`aria-label="${t.citationLabel(1)}"[^>]*>1<`))
    expect(html).not.toContain('[1]')
    expect(html).not.toContain(`aria-label="${t.citationLabel(99)}"`)
    expect(html).not.toContain(`aria-label="${t.citationLabel(5)}"`)
  })

  it('pins the search form and a collapsed status bar under the reading column', () => {
    mockState({
      phase: 'done',
      topic: 'rust async',
      steps: finishedSteps,
      resources: [resource],
      answer: guide,
    })
    const html = renderApp()
    expect(html).toContain('h-dvh')
    expect(html).toContain(`aria-label="${t.statusBarLabel}"`)
    expect(html).toContain(`aria-expanded="false"`)
    expect(html).toContain(t.showLog)
    expect(html).toContain(t.runSummary(finishedSteps.length, 1))
    expect(html).toContain('id="research-log-drawer"')
    expect(html).toContain('bg-success-soft')
    // Search stays pinned at the bottom of the column.
    expect(html).toContain(`id="topic"`)
    expect(html).toContain(t.search)
  })

  it('renders a summary without guide steps', () => {
    mockState({
      phase: 'done',
      topic: 'tokio',
      steps: [],
      resources: [resource],
      answer: summary,
    })
    const html = renderApp()
    expect(html).toContain('Tokio is an async runtime.')
    expect(html).not.toContain('Learn basics')
    expect(html).toContain('Futures')
    expect(html).toContain(`>${t.nextTopicsLabel}</p>`)
    expect(html).toContain(`>${t.sourcesHeading(1)}</h2>`)
    expect(html).toContain('border-t-brand')
  })

  it('falls back to the summary card when a guide has no steps', () => {
    mockState({
      phase: 'done',
      topic: 'empty guide',
      steps: [],
      resources: [resource],
      answer: {
        format: 'guide',
        overview: { text: 'Overview only.', sources: [1] },
        steps: [],
        next_topics: ['More'],
      },
    })
    const html = renderApp()
    expect(html).toContain('Overview only.')
    expect(html).toContain('border-t-brand')
    expect(html).not.toContain(`>${t.sourcesLabel}:</span>`)
    expect(html).toContain('More')
  })

  it('keeps related-topic text non-clickable and disables next-topic pills while a run is open', () => {
    mockState({
      phase: 'running',
      topic: 'rust async',
      stage: 'writing',
      done: 0,
      total: 0,
      steps: [
        {
          id: 'topics',
          label: 'Found 1 related topic',
          tags: ['Pinning in Rust'],
        },
      ],
      resources: [resource],
      answer: summary,
    })
    const html = renderApp()
    // Drawer is collapsed by default; expand StatusLogBar in unit tests for the chips.
    const drawer = renderToStaticMarkup(
      createElement(StatusLogBar, {
        state: {
          phase: 'running',
          topic: 'rust async',
          stage: 'writing',
          done: 0,
          total: 0,
          steps: [
            {
              id: 'topics',
              label: 'Found 1 related topic',
              tags: ['Pinning in Rust'],
            },
          ],
          resources: [resource],
          answer: summary,
        },
        defaultExpanded: true,
      }),
    )
    // Steps related topics get no onSearchTopic while running, so they stay plain text.
    expect(drawer).toContain('Pinning in Rust')
    expect(drawer).not.toContain(`aria-label="${t.searchTopic('Pinning in Rust')}"`)
    // Answer next topics stay buttons but are disabled while running.
    expect(html).toMatch(/disabled[^>]*>Futures</)
    expect(html).toContain(`aria-label="${t.searchTopic('Futures')}"`)
  })

  it('renders links only when there is no answer', () => {
    mockState({
      phase: 'done',
      topic: 'rust async',
      steps: [],
      resources: [resource],
    })
    const html = renderApp()
    expect(html).toContain(`>${t.sourcesHeading(1)}</h2>`)
    expect(html).toContain('Docs')
    expect(html).not.toContain('Start here.')
    expect(html).not.toContain('Tokio is an async runtime.')
  })

  it('keeps links and shows an error notice after a late failure', () => {
    mockState({
      phase: 'error',
      topic: 'rust async',
      steps: [],
      code: 'gateway_unreachable',
      resources: [resource],
    })
    const html = renderApp()
    expect(html).toContain(`>${t.sourcesHeading(1)}</h2>`)
    expect(html).toContain('Docs')
    expect(html).toContain(t.somethingWentWrong)
    expect(html).toContain(t.errors.gateway_unreachable.title)
  })

  it('collapses the finished status log above a guide so the answer stays in the reading column', () => {
    mockState({
      phase: 'done',
      topic: 'learn rust async',
      steps: finishedSteps,
      resources: [resource],
      answer: guide,
    })
    const html = renderApp()
    expect(html).toContain(`aria-expanded="false"`)
    expect(html).toContain(t.runSummary(finishedSteps.length, 1))
    expect(html).toContain(t.showLog)
    expect(html).toMatch(/id="research-log-drawer"[^>]*\bhidden\b/)
    expect(html).toContain('Start here.')
    expect(html).toContain('Learn basics')
  })

  it('collapses the finished status log above a short summary', () => {
    mockState({
      phase: 'done',
      topic: 'what is tokio',
      steps: finishedSteps,
      resources: [resource],
      answer: summary,
    })
    const html = renderApp()
    expect(html).toContain(`aria-expanded="false"`)
    expect(html).toContain(t.runSummary(finishedSteps.length, 1))
    expect(html).toMatch(/id="research-log-drawer"[^>]*\bhidden\b/)
    expect(html).toContain('Tokio is an async runtime.')
  })

  it('shows a live status line with spinner and log toggle while the run is still going', () => {
    mockState({
      phase: 'running',
      topic: 'learn rust async',
      stage: 'writing',
      done: 0,
      total: 0,
      steps: finishedSteps,
    })
    const html = renderApp()
    expect(html).toContain(`aria-expanded="false"`)
    expect(html).toContain(t.stages.writing)
    expect(html).toContain(t.logToggle(finishedSteps.length))
    expect(html).toContain('status-spinner')
    expect(html).toContain('Read tokio.rs')
    expect(html).toMatch(/id="research-log-drawer"[^>]*\bhidden\b/)
  })

  it('collapses the status log on a links-only finish and still shows sources', () => {
    mockState({
      phase: 'done',
      topic: 'rust async',
      steps: finishedSteps,
      resources: [resource],
    })
    const html = renderApp()
    expect(html).toContain(`aria-expanded="false"`)
    expect(html).toContain(t.runSummary(finishedSteps.length, 1))
    expect(html).toMatch(/id="research-log-drawer"[^>]*\bhidden\b/)
    expect(html).toContain(`>${t.sourcesHeading(1)}</h2>`)
    expect(html).toContain('Docs')
  })

  it('collapses the status log after a late failure but keeps the error notice visible', () => {
    mockState({
      phase: 'error',
      topic: 'rust async',
      steps: finishedSteps,
      code: 'gateway_unreachable',
      resources: [resource],
    })
    const html = renderApp()
    expect(html).toContain(`aria-expanded="false"`)
    expect(html).toMatch(/id="research-log-drawer"[^>]*\bhidden\b/)
    expect(html).toContain(t.somethingWentWrong)
    expect(html).toContain(t.errors.gateway_unreachable.title)
    expect(html).toContain(t.runFailed)
    expect(html).not.toContain('bg-success-soft')
    expect(html).toContain('Docs')
  })

  it('shows sources in the sidebar with fetch status pills and an external link control', () => {
    const resources = manyResources(3).map((item, i) =>
      i === 0
        ? { ...item, fetchStatus: 'read' as const }
        : i === 1
          ? { ...item, fetchStatus: 'failed' as const, error: 'timeout' }
          : { ...item, fetchStatus: 'not_fetched' as const },
    )
    mockState({
      phase: 'done',
      topic: 'what is tokio',
      steps: [],
      resources,
      answer: summary,
    })
    const html = renderApp()
    expect(html).toContain(`>${t.sourcesHeading(resources.length)}</h2>`)
    expect(html).toContain('id="sources-sidebar"')
    expect(html).toContain(t.sourcesHeading(resources.length))
    expect(html).toContain('Source 1')
    expect(html).toContain(`id="${sourceElementId('dock', 3)}"`)
    expect(html).not.toContain('Reason for source')
    expect(html).toContain('title="Long title with 非同期ランタイム')
    expect(html).toContain('line-clamp-2')
    expect(html).toContain('example.com')
    expect(html).toContain(t.kinds.documentation)
    expect(html).toContain(t.fetchStatus.read)
    expect(html).toContain(t.fetchStatus.failed)
    expect(html).toContain(t.fetchStatus.not_fetched)
    expect(html).toContain('↗')
    expect(html).toContain(t.opensInNewTab)
  })

  it('docks the sources sidebar flush on wide layouts while centering readable content', () => {
    mockState({
      phase: 'done',
      topic: 'rust async',
      steps: finishedSteps,
      resources: [resource],
      answer: summary,
    })
    const html = renderApp()
    expect(html).toContain('flex min-h-0 w-full flex-1')
    expect(html).toContain('flex min-h-0 min-w-0 flex-1 flex-col')
    expect(html).toContain('mx-auto w-full max-w-[45rem]')
    expect(html).toContain('hidden h-full w-[26.5rem] shrink-0 lg:flex')
    expect(html).not.toContain('w-[min(100%,26.5rem)] shrink-0')
    expect(html).not.toContain('mx-auto flex min-h-0 w-full max-w-[45rem] flex-1 flex-col')
  })
})

describe('Status log disclosure', () => {
  it('expands the finished log drawer and exposes the open state to assistive tech', () => {
    const state = {
      phase: 'done' as const,
      topic: 'learn rust async',
      steps: finishedSteps,
      resources: [resource],
    }
    const collapsed = renderToStaticMarkup(
      createElement(StatusLogBar, { state, defaultExpanded: false }),
    )
    expect(collapsed).toContain(`aria-expanded="false"`)
    expect(collapsed).toContain(t.showLog)
    expect(collapsed).toMatch(/id="research-log-drawer"[^>]*\bhidden\b/)
    expect(collapsed).toContain('aria-controls="research-log-drawer"')
    expect(collapsed).toContain('id="research-steps"')

    const expanded = renderToStaticMarkup(
      createElement(StatusLogBar, { state, defaultExpanded: true }),
    )
    expect(expanded).toContain(`aria-expanded="true"`)
    expect(expanded).toContain(t.hideLog)
    expect(expanded).not.toMatch(/id="research-log-drawer"[^>]*\bhidden\b/)
    expect(expanded).toContain('Found 3 related topics')
    expect(expanded).toContain('Searched “learn rust async”')
    expect(expanded).toContain('Read tokio.rs')
  })

  it('closes the log drawer when Escape is pressed', async () => {
    const user = userEvent.setup()
    const state = {
      phase: 'done' as const,
      topic: 'learn rust async',
      steps: finishedSteps,
      resources: [resource],
    }
    render(createElement(StatusLogBar, { state, defaultExpanded: true }))
    expect(document.getElementById('research-log-drawer')?.hidden).toBe(false)
    expect(screen.getByText(t.hideLog)).toBeTruthy()
    await user.keyboard('{Escape}')
    expect(document.getElementById('research-log-drawer')?.hidden).toBe(true)
    expect(screen.getByText(t.showLog)).toBeTruthy()
  })

  it('restores focus to the toggle when Escape closes the drawer from inside it', async () => {
    const user = userEvent.setup()
    const state = {
      phase: 'done' as const,
      topic: 'learn rust async',
      steps: finishedSteps,
      resources: [resource],
    }
    render(createElement(StatusLogBar, { state, defaultExpanded: true }))
    const toggle = screen.getByRole('button', { expanded: true })
    const drawer = document.getElementById('research-log-drawer')
    expect(drawer).not.toBeNull()
    const focusTarget = document.createElement('button')
    focusTarget.textContent = 'Inside log'
    drawer!.appendChild(focusTarget)
    focusTarget.focus()
    expect(document.activeElement).toBe(focusTarget)

    await user.keyboard('{Escape}')
    expect(drawer?.hidden).toBe(true)
    expect(document.activeElement).toBe(toggle)
    focusTarget.remove()
  })

  it('scopes role=status to the summary text and avoids duplicating the stage before step 1', () => {
    const early = {
      phase: 'running' as const,
      topic: 'rust async',
      stage: 'exploring' as const,
      done: 0,
      total: 0,
      steps: [] as typeof finishedSteps,
    }
    const earlyHtml = renderToStaticMarkup(createElement(StatusLogBar, { state: early }))
    expect(earlyHtml).toContain(t.stages.exploring)
    expect(earlyHtml.match(new RegExp(t.stages.exploring, 'g'))).toHaveLength(1)
    expect(earlyHtml).toContain('role="status"')
    expect(earlyHtml).not.toMatch(/role="status"[^>]*>[\s\S]*<button/)
    expect(earlyHtml).toMatch(/role="status"[^>]*>[\s\S]*?Finding related topics/)

    const withSteps = {
      phase: 'running' as const,
      topic: 'rust async',
      stage: 'searching' as const,
      done: 1,
      total: 3,
      steps: finishedSteps.slice(0, 1),
    }
    const withStepsHtml = renderToStaticMarkup(createElement(StatusLogBar, { state: withSteps }))
    expect(withStepsHtml).toContain(t.stages.searchingProgress(1, 3))
    expect(withStepsHtml).toContain(finishedSteps[0]!.label)
    expect(withStepsHtml).toMatch(/role="status"[^>]*>[\s\S]*?Found 3 related topics/)
    // Toggle button must not itself be the status live region.
    expect(withStepsHtml).not.toMatch(/<button[^>]*role="status"/)
  })

  it('renders chronological Steps entries for the drawer', () => {
    const html = renderToStaticMarkup(createElement(Steps, { steps: finishedSteps }))
    expect(html).toContain('id="research-steps"')
    expect(html).toContain('Found 3 related topics')
    expect(html).toContain('Searched “learn rust async”')
    expect(html).toContain('Read tokio.rs')
  })

  it('shows an error badge instead of the green success check when the run failed', () => {
    const state = {
      phase: 'error' as const,
      topic: 'rust async',
      steps: finishedSteps,
      code: 'gateway_unreachable' as const,
      resources: [resource],
    }
    const html = renderToStaticMarkup(createElement(StatusLogBar, { state }))
    expect(html).toContain(t.runFailed)
    expect(html).toContain(t.errors.gateway_unreachable.title)
    expect(html).toContain('bg-destructive/10')
    expect(html).toContain('text-destructive')
    expect(html).toContain('bg-destructive/5')
    expect(html).not.toContain('bg-success-soft')
    expect(html).not.toContain('text-success-foreground')
    expect(html).not.toContain(t.runSummary(finishedSteps.length, 1))
  })
})

describe('Sources sidebar', () => {
  it('renders every source with status pills and a separate external link', () => {
    const resources = manyResources(3)
    const html = renderToStaticMarkup(
      createElement(SourcesSidebar, {
        resources,
        highlight: null,
        variant: 'dock',
      }),
    )
    expect(html).toContain('id="sources-sidebar"')
    expect(html).toContain(`id="${sourceElementId('dock', 1)}"`)
    expect(html).toContain(`id="${sourceElementId('dock', 3)}"`)
    expect(html).toContain(t.fetchStatus.not_fetched)
    expect(html).toContain('↗')
    expect(html).toContain(t.opensInNewTab)
    expect(html).toContain('target="_blank"')
  })

  it('scopes source ids by variant so dock and drawer do not collide', () => {
    expect(sourceElementId('dock', 2)).toBe('source-dock-2')
    expect(sourceElementId('drawer', 2)).toBe('source-drawer-2')
    const resources = manyResources(1)
    const dock = renderToStaticMarkup(
      createElement(SourcesSidebar, { resources, highlight: null, variant: 'dock' }),
    )
    const drawer = renderToStaticMarkup(
      createElement(SourcesSidebar, {
        resources,
        highlight: null,
        variant: 'drawer',
        open: true,
        onClose: () => {},
      }),
    )
    expect(dock).toContain(`id="${sourceElementId('dock', 1)}"`)
    expect(drawer).toContain(`id="${sourceElementId('drawer', 1)}"`)
    expect(drawer).toContain('role="dialog"')
    expect(drawer).toContain('aria-modal="true"')
  })

  it('uses a dialog with a single close control and restores focus on close', async () => {
    const user = userEvent.setup()
    const onClose = vi.fn()
    const resources = manyResources(2)
    const toggle = document.createElement('button')
    toggle.textContent = 'Open sources'
    document.body.appendChild(toggle)
    toggle.focus()

    const { rerender } = render(
      createElement(SourcesSidebar, {
        resources,
        highlight: null,
        variant: 'drawer',
        open: true,
        onClose,
      }),
    )

    expect(screen.getByRole('dialog', { name: t.sourcesPanelLabel })).toBeTruthy()
    expect(screen.getByRole('dialog').getAttribute('aria-modal')).toBe('true')
    expect(screen.getAllByLabelText(t.closeSources)).toHaveLength(1)
    expect(document.activeElement).toBe(screen.getByLabelText(t.closeSources))

    await user.keyboard('{Escape}')
    expect(onClose).toHaveBeenCalled()

    rerender(
      createElement(SourcesSidebar, {
        resources,
        highlight: null,
        variant: 'drawer',
        open: false,
        onClose,
      }),
    )
    expect(document.activeElement).toBe(toggle)
    toggle.remove()
  })

  it('keeps focus inside the open drawer across re-renders with a fresh onClose', async () => {
    const user = userEvent.setup()
    const resources = manyResources(2)
    const toggle = document.createElement('button')
    toggle.textContent = 'Open sources'
    document.body.appendChild(toggle)
    toggle.focus()

    const { rerender } = render(
      createElement(SourcesSidebar, {
        resources,
        highlight: null,
        variant: 'drawer',
        open: true,
        onClose: () => {},
      }),
    )

    const closeBtn = screen.getByLabelText(t.closeSources)
    expect(document.activeElement).toBe(closeBtn)

    // Simulate App re-rendering with a new inline onClose and a highlight flash.
    const onClose = vi.fn()
    rerender(
      createElement(SourcesSidebar, {
        resources,
        highlight: { index: 1, key: 1 },
        variant: 'drawer',
        open: true,
        onClose,
      }),
    )
    expect(document.activeElement).toBe(closeBtn)

    await user.keyboard('{Escape}')
    expect(onClose).toHaveBeenCalled()

    rerender(
      createElement(SourcesSidebar, {
        resources,
        highlight: { index: 1, key: 1 },
        variant: 'drawer',
        open: false,
        onClose,
      }),
    )
    expect(document.activeElement).toBe(toggle)
    toggle.remove()
  })

  it('treats missing or broken matchMedia as a narrow viewport', () => {
    expect(isNarrowSourcesViewport(null as never)).toBe(true)
    expect(
      isNarrowSourcesViewport(() => {
        throw new Error('matchMedia unavailable')
      }),
    ).toBe(true)
    expect(isNarrowSourcesViewport(() => ({ matches: true }) as MediaQueryList)).toBe(false)
    expect(isNarrowSourcesViewport(() => ({ matches: false }) as MediaQueryList)).toBe(true)
  })
})

describe('citation click highlights sidebar sources', () => {
  beforeEach(() => {
    useResearchMock.mockReset()
    Element.prototype.scrollIntoView = vi.fn()
  })

  it('scrolls the desktop dock source without opening the mobile drawer', async () => {
    const user = userEvent.setup()
    const resources = manyResources(8)
    mockState({
      phase: 'done',
      topic: 'what is tokio',
      steps: [],
      resources,
      answer: {
        format: 'summary',
        overview: { text: 'Tokio is an async runtime.', sources: [8] },
        steps: [],
        next_topics: [],
      },
    })
    vi.stubGlobal('matchMedia', () => ({ matches: true, addListener: () => {}, removeListener: () => {} }))

    render(createElement(App))

    expect(document.getElementById(sourceElementId('dock', 8))).not.toBeNull()
    expect(document.getElementById('sources-drawer')).toBeNull()
    await user.click(screen.getByRole('button', { name: t.citationLabel(8) }))
    expect(document.getElementById('sources-drawer')).toBeNull()
    expect(document.getElementById(sourceElementId('dock', 8))).not.toBeNull()
    expect(Element.prototype.scrollIntoView).toHaveBeenCalled()
    vi.unstubAllGlobals()
  })

  it('opens the source viewer from a citation on a narrow viewport without leaving the drawer open', async () => {
    const user = userEvent.setup()
    const resources = manyResources(8)
    mockState({
      phase: 'done',
      topic: 'what is tokio',
      steps: [],
      resources,
      answer: {
        format: 'summary',
        overview: { text: 'Tokio is an async runtime.', sources: [8] },
        steps: [],
        next_topics: [],
      },
    })
    vi.stubGlobal('matchMedia', () => ({ matches: false, addListener: () => {}, removeListener: () => {} }))

    render(createElement(App))
    await user.click(screen.getByRole('button', { name: t.citationLabel(8) }))
    expect(screen.getByRole('button', { name: t.backToSummary })).toBeTruthy()
    expect(document.getElementById('sources-drawer')).toBeNull()
    vi.unstubAllGlobals()
  })
})

describe('Progress remount on search', () => {
  beforeEach(() => {
    useResearchMock.mockReset()
    Element.prototype.scrollIntoView = vi.fn()
  })

  const summaryWithSources = {
    format: 'summary' as const,
    overview: { text: 'Tokio is an async runtime.', sources: [8] },
    steps: [] as Answer['steps'],
    next_topics: [] as string[],
  }

  it('keeps sidebar sources when a run goes from running to done', () => {
    const resources = manyResources(8)
    const start = vi.fn()
    const runningState: ResearchState = {
      phase: 'running',
      topic: 'what is tokio',
      stage: 'writing',
      done: 0,
      total: 0,
      steps: [],
      resources,
      answer: summaryWithSources,
    }
    const doneState: ResearchState = {
      phase: 'done',
      topic: 'what is tokio',
      steps: [],
      resources,
      answer: summaryWithSources,
    }

    useResearchMock.mockReturnValue({ state: runningState, start, reset: vi.fn() })
    const { rerender } = render(createElement(App))
    expect(document.getElementById(sourceElementId('dock', 8))).not.toBeNull()

    useResearchMock.mockReturnValue({ state: doneState, start, reset: vi.fn() })
    rerender(createElement(App))
    expect(document.getElementById(sourceElementId('dock', 8))).not.toBeNull()
  })

  it('resets the sources drawer after a repeated search for the same topic', async () => {
    const user = userEvent.setup()
    const resources = manyResources(8)
    const start = vi.fn()
    const doneState: ResearchState = {
      phase: 'done',
      topic: 'what is tokio',
      steps: [],
      resources,
      answer: summaryWithSources,
    }

    useResearchMock.mockReturnValue({ state: doneState, start, reset: vi.fn() })
    const { rerender } = render(createElement(App))

    await user.click(screen.getByRole('button', { name: t.sourcesHeading(8) }))
    expect(document.getElementById('sources-drawer')).not.toBeNull()
    expect(screen.getByRole('dialog')).toBeTruthy()

    const input = screen.getByLabelText(t.topicLabel)
    fireEvent.change(input, { target: { value: 'what is tokio' } })
    await user.click(screen.getByRole('button', { name: t.search }))
    expect(start).toHaveBeenCalledWith('what is tokio', expect.anything())

    useResearchMock.mockReturnValue({
      state: {
        phase: 'running',
        topic: 'what is tokio',
        stage: 'exploring',
        done: 0,
        total: 0,
        steps: [],
      },
      start,
      reset: vi.fn(),
    })
    rerender(createElement(App))
    expect(document.getElementById('sources-drawer')).toBeNull()

    useResearchMock.mockReturnValue({ state: doneState, start, reset: vi.fn() })
    rerender(createElement(App))
    expect(document.getElementById(sourceElementId('dock', 8))).not.toBeNull()
  })
})

describe('GuideView', () => {
  const guideProps = {
    overview: guide.overview,
    steps: guide.steps,
    nextTopics: guide.next_topics,
    sourceCount: 5,
    onCite: () => {},
    onSearchTopic: () => {},
    searchDisabled: false,
  }

  it('defaults to one-step view with Previous disabled on the first step', () => {
    const html = renderToStaticMarkup(createElement(GuideView, guideProps))
    expect(html).toContain(t.oneStep)
    expect(html).toContain(t.stepOf(1, 2))
    expect(html).toContain('Learn basics')
    expect(html).not.toContain('Define Asynchronous Functions')
    expect(html).toContain(`aria-label="${t.goToStep(1)}"`)
    expect(html).toContain(`aria-label="${t.goToStep(2)}"`)
    expect(html).toContain(`disabled="" class="border-border`)
    expect(html).not.toContain(`disabled="" class="bg-brand`)
    expect(html).not.toContain(`>${t.nextTopicsLabel}</p>`)
    expect(html).not.toContain('tabindex="0"')
    expect(html).toContain('rounded-full')
    expect(html).toContain('size-6')
  })

  it('shows next topics and disables Next on the last step', () => {
    const html = renderToStaticMarkup(
      createElement(GuideView, { ...guideProps, defaultStepIndex: 1 }),
    )
    expect(html).toContain(t.stepOf(2, 2))
    expect(html).toContain('Define Asynchronous Functions')
    expect(html).not.toContain('Learn basics')
    expect(html).toContain(`>${t.nextTopicsLabel}</p>`)
    expect(html).toContain('Tokio')
    expect(html).toContain(`disabled="" class="bg-brand`)
    expect(html).not.toContain(`disabled="" class="border-border`)
  })

  it('shows every card and no Prev/Next in all-steps mode', () => {
    const html = renderToStaticMarkup(createElement(GuideView, { ...guideProps, defaultMode: 'all' }))
    expect(html).toContain(t.stepsCount(2))
    expect(html).toContain('Learn basics')
    expect(html).toContain('Define Asynchronous Functions')
    expect(html).not.toContain(t.previousStep)
    expect(html).not.toContain(t.nextStep)
    expect(html).toContain(`>${t.nextTopicsLabel}</p>`)
  })

  it('handles a one-step guide without next/previous confusion', () => {
    const html = renderToStaticMarkup(
      createElement(GuideView, {
        ...guideProps,
        steps: [guide.steps[0]],
        nextTopics: ['Only topic'],
      }),
    )
    expect(html).toContain(t.stepOf(1, 1))
    expect(html).toContain('Learn basics')
    expect(html).toContain(`>${t.nextTopicsLabel}</p>`)
    expect(html).toContain(`disabled="" class="border-border`)
    expect(html).toContain(`disabled="" class="bg-brand`)
  })

  it('moves with Next, Previous, and step dots when those controls are clicked', async () => {
    const user = userEvent.setup()
    render(createElement(GuideView, guideProps))

    expect(screen.getByText(t.stepOf(1, 2))).toBeTruthy()
    expect(screen.getByText('Learn basics')).toBeTruthy()

    await user.click(screen.getByRole('button', { name: t.nextStep }))
    expect(screen.getByText(t.stepOf(2, 2))).toBeTruthy()
    expect(screen.getByText('Define Asynchronous Functions')).toBeTruthy()
    expect(screen.queryByText('Learn basics')).toBeNull()

    await user.click(screen.getByRole('button', { name: t.previousStep }))
    expect(screen.getByText(t.stepOf(1, 2))).toBeTruthy()
    expect(screen.getByText('Learn basics')).toBeTruthy()

    await user.click(screen.getByRole('button', { name: t.goToStep(2) }))
    expect(screen.getByText(t.stepOf(2, 2))).toBeTruthy()
    expect(screen.getByText('Define Asynchronous Functions')).toBeTruthy()
  })

  it('switches between one-step and all-steps when the view buttons are clicked', async () => {
    const user = userEvent.setup()
    render(createElement(GuideView, guideProps))

    expect(screen.getByRole('button', { name: t.oneStep }).getAttribute('aria-pressed')).toBe('true')
    expect(screen.queryByText('Define Asynchronous Functions')).toBeNull()

    await user.click(screen.getByRole('button', { name: t.allSteps }))
    expect(screen.getByRole('button', { name: t.allSteps }).getAttribute('aria-pressed')).toBe('true')
    expect(screen.getByText(t.stepsCount(2))).toBeTruthy()
    expect(screen.getByText('Learn basics')).toBeTruthy()
    expect(screen.getByText('Define Asynchronous Functions')).toBeTruthy()
    expect(screen.queryByRole('button', { name: t.nextStep })).toBeNull()

    await user.click(screen.getByRole('button', { name: t.oneStep }))
    expect(screen.getByRole('button', { name: t.oneStep }).getAttribute('aria-pressed')).toBe('true')
    expect(screen.getByText(t.stepOf(1, 2))).toBeTruthy()
    expect(screen.queryByText('Define Asynchronous Functions')).toBeNull()
  })

  it('moves with arrow keys on guide controls and ignores modifier combinations', async () => {
    const user = userEvent.setup()
    render(createElement(GuideView, guideProps))

    const next = screen.getByRole('button', { name: t.nextStep })
    next.focus()
    await user.keyboard('{ArrowRight}')
    expect(screen.getByText(t.stepOf(2, 2))).toBeTruthy()
    expect(screen.getByText('Define Asynchronous Functions')).toBeTruthy()

    const prev = screen.getByRole('button', { name: t.previousStep })
    expect(document.activeElement).toBe(prev)
    await user.keyboard('{ArrowLeft}')
    expect(screen.getByText(t.stepOf(1, 2))).toBeTruthy()
    expect(screen.getByText('Learn basics')).toBeTruthy()

    screen.getByRole('button', { name: t.nextStep }).focus()
    await user.keyboard('{Alt>}{ArrowRight}{/Alt}')
    expect(screen.getByText(t.stepOf(1, 2))).toBeTruthy()
    await user.keyboard('{Control>}{ArrowRight}{/Control}')
    expect(screen.getByText(t.stepOf(1, 2))).toBeTruthy()
    await user.keyboard('{Meta>}{ArrowRight}{/Meta}')
    expect(screen.getByText(t.stepOf(1, 2))).toBeTruthy()
  })

  it('keeps arrow keys working after Next becomes disabled on the last step', async () => {
    const user = userEvent.setup()
    render(createElement(GuideView, guideProps))

    const next = screen.getByRole('button', { name: t.nextStep })
    next.focus()
    await user.click(next)

    expect(screen.getByText(t.stepOf(2, 2))).toBeTruthy()
    expect((screen.getByRole('button', { name: t.nextStep }) as HTMLButtonElement).disabled).toBe(true)
    expect(document.activeElement).toBe(screen.getByRole('button', { name: t.previousStep }))

    await user.keyboard('{ArrowLeft}')
    expect(screen.getByText(t.stepOf(1, 2))).toBeTruthy()
    expect(screen.getByText('Learn basics')).toBeTruthy()
  })

  it('keeps arrow keys working after Previous becomes disabled on the first step', async () => {
    const user = userEvent.setup()
    render(createElement(GuideView, { ...guideProps, defaultStepIndex: 1 }))

    const prev = screen.getByRole('button', { name: t.previousStep })
    prev.focus()
    await user.click(prev)

    expect(screen.getByText(t.stepOf(1, 2))).toBeTruthy()
    expect((screen.getByRole('button', { name: t.previousStep }) as HTMLButtonElement).disabled).toBe(true)
    expect(document.activeElement).toBe(screen.getByRole('button', { name: t.nextStep }))

    await user.keyboard('{ArrowRight}')
    expect(screen.getByText(t.stepOf(2, 2))).toBeTruthy()
    expect(screen.getByText('Define Asynchronous Functions')).toBeTruthy()
  })

  it('does not move focus after Alt+ArrowRight then a last-step dot click on body', async () => {
    const user = userEvent.setup()
    render(
      createElement(GuideView, {
        ...guideProps,
        steps: [
          ...guide.steps,
          { title: 'Step three', explanation: 'Third.', try_this: '', sources: [1] },
        ],
      }),
    )

    screen.getByRole('button', { name: t.nextStep }).focus()
    await user.keyboard('{Alt>}{ArrowRight}{/Alt}')
    expect(screen.getByText(t.stepOf(1, 3))).toBeTruthy()

    // Safari-like: later navigation can leave focus on <body>. fireEvent.click
    // must not move focus onto the dot the way user.click would.
    document.body.focus()
    expect(document.activeElement).toBe(document.body)
    fireEvent.click(screen.getByRole('button', { name: t.goToStep(3) }))
    expect(screen.getByText(t.stepOf(3, 3))).toBeTruthy()
    expect(document.activeElement).toBe(document.body)

    // Allow layout/rAF/timeout handoff slots to run if a stale mark wrongly remains.
    await new Promise((r) => requestAnimationFrame(() => setTimeout(r, 0)))
    expect(document.activeElement).toBe(document.body)
  })

  it('does not move focus after a no-op ArrowLeft then a last-step dot click on body', async () => {
    const user = userEvent.setup()
    render(createElement(GuideView, guideProps))

    // On step 1, Next is focused; ArrowLeft does not change the step.
    screen.getByRole('button', { name: t.nextStep }).focus()
    await user.keyboard('{ArrowLeft}')
    expect(screen.getByText(t.stepOf(1, 2))).toBeTruthy()

    document.body.focus()
    expect(document.activeElement).toBe(document.body)
    fireEvent.click(screen.getByRole('button', { name: t.goToStep(2) }))
    expect(screen.getByText(t.stepOf(2, 2))).toBeTruthy()
    expect(document.activeElement).toBe(document.body)

    await new Promise((r) => requestAnimationFrame(() => setTimeout(r, 0)))
    expect(document.activeElement).toBe(document.body)
  })

})

describe('guide search resets one-step view', () => {
  beforeEach(() => {
    useResearchMock.mockReset()
    Element.prototype.scrollIntoView = vi.fn()
  })

  it('returns to step 1 after a new search for the same topic', async () => {
    const user = userEvent.setup()
    const start = vi.fn()
    const doneState: ResearchState = {
      phase: 'done',
      topic: 'learn rust async',
      steps: finishedSteps,
      resources: [resource],
      answer: guide,
    }

    useResearchMock.mockReturnValue({ state: doneState, start, reset: vi.fn() })
    const { rerender } = render(createElement(App))

    expect(screen.getByText(t.stepOf(1, 2))).toBeTruthy()
    await user.click(screen.getByRole('button', { name: t.nextStep }))
    expect(screen.getByText(t.stepOf(2, 2))).toBeTruthy()
    expect(screen.getByText('Define Asynchronous Functions')).toBeTruthy()

    // Same topic again: submitting bumps searchKey so Progress remounts.
    await user.type(screen.getByLabelText(t.topicLabel), 'learn rust async')
    await user.click(screen.getByRole('button', { name: t.search }))
    expect(start).toHaveBeenCalledWith('learn rust async', expect.anything())

    useResearchMock.mockReturnValue({
      state: {
        phase: 'running',
        topic: 'learn rust async',
        stage: 'writing',
        done: 0,
        total: 0,
        steps: finishedSteps,
      },
      start,
      reset: vi.fn(),
    })
    rerender(createElement(App))

    useResearchMock.mockReturnValue({ state: doneState, start, reset: vi.fn() })
    rerender(createElement(App))

    expect(screen.getByText(t.stepOf(1, 2))).toBeTruthy()
    expect(screen.getByText('Learn basics')).toBeTruthy()
    expect(screen.queryByText('Define Asynchronous Functions')).toBeNull()
  })
})

describe('guide navigation helpers', () => {
  it('clamps step indexes to the valid range', () => {
    expect(clampGuideStep(-1, 6)).toBe(0)
    expect(clampGuideStep(0, 6)).toBe(0)
    expect(clampGuideStep(5, 6)).toBe(5)
    expect(clampGuideStep(9, 6)).toBe(5)
    expect(clampGuideStep(2, 0)).toBe(0)
  })

  it('maps plain arrow keys to a step delta and ignores modifiers', () => {
    const plain = { mode: 'one' as const, altKey: false, ctrlKey: false, metaKey: false }
    expect(guideArrowDelta('ArrowLeft', plain)).toBe(-1)
    expect(guideArrowDelta('ArrowRight', plain)).toBe(1)
    expect(guideArrowDelta('ArrowRight', { ...plain, mode: 'all' })).toBe(0)
    expect(guideArrowDelta('ArrowLeft', { ...plain, altKey: true })).toBe(0)
    expect(guideArrowDelta('ArrowRight', { ...plain, metaKey: true })).toBe(0)
    expect(guideArrowDelta('ArrowRight', { ...plain, ctrlKey: true })).toBe(0)
    expect(guideArrowDelta('Enter', plain)).toBe(0)
  })
})

describe('GuideStepCard', () => {
  it('renders the practice box and step sources footer', () => {
    const html = renderToStaticMarkup(
      createElement(GuideStepCard, {
        step: {
          title: 'Define Asynchronous Functions',
          explanation: 'Use async fn.',
          try_this: 'Write a small async fn.',
          sources: [2],
        },
        index: 2,
        sourceCount: 5,
        onCite: () => {},
      }),
    )
    expect(html).toContain('Define Asynchronous Functions')
    expect(html).toContain('<h2')
    expect(html).toContain('Use async fn.')
    expect(html).toContain(t.tryThisLabel)
    expect(html).toContain('Write a small async fn.')
    expect(html).toContain('bg-practice')
    expect(html).toContain('border-practice-border')
    expect(html).toContain('border-l-practice-accent')
    expect(html).toContain('border-l-4')
    expect(html).toMatch(/bg-practice[^"]*rounded-\[12px\]/)
    expect(html).toContain(`>${t.sourcesLabel}:</span>`)
    expect(html).toContain(`aria-label="${t.citationLabel(2)}"`)
    expect(html).toContain('border-t-brand')
  })

  it('shows the code of a step and copies it', async () => {
    const user = userEvent.setup()
    render(
      createElement(GuideStepCard, {
        step: {
          title: 'Install',
          explanation: 'Add the package.',
          try_this: '',
          sources: [1],
          code: [{ language: 'bash', text: 'cargo add tokio\ncargo run' }],
        },
        index: 1,
        sourceCount: 1,
        onCite: () => {},
      }),
    )
    expect(screen.getByText('bash')).toBeTruthy()
    expect(document.querySelector('pre code')?.textContent).toBe('cargo add tokio\ncargo run')

    await user.click(screen.getByRole('button', { name: t.copyMarkdown }))
    expect(await screen.findByText(t.copied)).toBeTruthy()
    expect(await navigator.clipboard.readText()).toBe('cargo add tokio\ncargo run')
  })

  it('hides the practice box when try_this is empty', () => {
    const html = renderToStaticMarkup(
      createElement(GuideStepCard, {
        step: {
          title: 'Read the docs',
          explanation: 'Start with the book.',
          try_this: '',
          sources: [1],
        },
        index: 1,
        sourceCount: 3,
        onCite: () => {},
      }),
    )
    expect(html).toContain('Read the docs')
    expect(html).not.toContain('bg-practice')
    expect(html).not.toContain(t.tryThisLabel)
  })

  it('hides the sources footer when a step has no valid sources', () => {
    const html = renderToStaticMarkup(
      createElement(GuideStepCard, {
        step: {
          title: 'No sources here',
          explanation: 'Nothing to cite.',
          try_this: '',
          sources: [99],
        },
        index: 3,
        sourceCount: 2,
        onCite: () => {},
      }),
    )
    expect(html).toContain('No sources here')
    expect(html).not.toContain(`>${t.sourcesLabel}:</span>`)
    expect(html).not.toContain(`aria-label="${t.citationLabel(99)}"`)
  })
})

describe('SourceMarkdownViewer integration', () => {
  beforeEach(() => {
    useResearchMock.mockReset()
    Element.prototype.scrollIntoView = vi.fn()
  })

  function resourcesForViewer() {
    return [
      {
        ...trackResources([resourceBase])[0]!,
        fetchStatus: 'read' as const,
        markdown: '# Docs\n\nSafe [link](https://example.com).\n\n<script>nope</script>',
      },
      {
        ...trackResources([
          {
            url: 'https://example.com/two',
            title: 'Second',
            kind: 'article' as const,
            reason: 'r',
          },
        ])[0]!,
        fetchStatus: 'failed' as const,
        error: 'Mock crawl failed',
        markdown: '',
      },
      {
        ...trackResources([
          {
            url: 'https://example.com/video',
            title: 'Talk',
            kind: 'video' as const,
            reason: 'r',
          },
        ])[0]!,
        fetchStatus: 'skipped_video' as const,
      },
      {
        ...trackResources([
          {
            url: 'https://example.com/skip',
            title: 'Skipped',
            kind: 'article' as const,
            reason: 'r',
          },
        ])[0]!,
        fetchStatus: 'not_fetched' as const,
      },
    ]
  }

  it('opens Markdown from a citation, switches sources in the sidebar, and preserves guide step mode', async () => {
    const user = userEvent.setup()
    const resources = resourcesForViewer()
    mockState({
      phase: 'done',
      topic: 'learn rust async',
      steps: finishedSteps,
      resources,
      answer: guide,
    })
    const writeText = vi.fn().mockResolvedValue(undefined)
    vi.stubGlobal('navigator', {
      ...navigator,
      clipboard: { writeText },
    })

    render(createElement(App))

    await user.click(screen.getByRole('button', { name: t.allSteps }))
    expect(screen.getByText('Define Asynchronous Functions')).toBeTruthy()

    await user.click(screen.getAllByRole('button', { name: t.citationLabel(1) })[0]!)
    expect(screen.getByRole('button', { name: t.backToGuide })).toBeTruthy()
    expect(screen.getByRole('heading', { level: 3, name: 'Docs' })).toBeTruthy()
    expect(screen.queryByText('Define Asynchronous Functions')).toBeNull()

    await user.click(screen.getByRole('button', { name: t.copyMarkdown }))
    expect(writeText).toHaveBeenCalledWith(resources[0]!.markdown)
    expect(screen.getByText(t.copied)).toBeTruthy()

    const secondRows = screen.getAllByText('Second')
    await user.click(secondRows[0]!.closest('button') ?? secondRows[0]!)
    expect(screen.getByText(t.sourceFailedTitle)).toBeTruthy()
    expect(screen.getByText('Mock crawl failed')).toBeTruthy()

    await user.click(screen.getByRole('button', { name: t.backToGuide }))
    expect(screen.getByText('Define Asynchronous Functions')).toBeTruthy()
    expect(screen.getByRole('button', { name: t.allSteps }).getAttribute('aria-pressed')).toBe('true')
    vi.unstubAllGlobals()
  })

  it('shows skipped video and not-fetched states from the sidebar', async () => {
    const user = userEvent.setup()
    mockState({
      phase: 'done',
      topic: 'tokio',
      steps: [],
      resources: resourcesForViewer(),
      answer: summary,
    })
    render(createElement(App))

    await user.click(screen.getAllByText('Talk')[0]!.closest('button') ?? screen.getAllByText('Talk')[0]!)
    expect(screen.getByRole('button', { name: t.backToSummary })).toBeTruthy()
    expect(screen.getByText(t.sourceSkippedVideo)).toBeTruthy()

    await user.click(
      screen.getAllByText('Skipped')[0]!.closest('button') ?? screen.getAllByText('Skipped')[0]!,
    )
    expect(screen.getByText(t.sourceNotFetched)).toBeTruthy()
  })

  it('marks the selected sidebar row with aria-current', async () => {
    const user = userEvent.setup()
    mockState({
      phase: 'done',
      topic: 'tokio',
      steps: [],
      resources: resourcesForViewer(),
      answer: summary,
    })
    render(createElement(App))
    await user.click(screen.getByRole('button', { name: t.citationLabel(1) }))
    const current = document.querySelector('[aria-current="true"]')
    expect(current).not.toBeNull()
    expect(current?.textContent).toContain('Docs')
  })

  it('shows an empty-content message for empty and whitespace-only read markdown', async () => {
    const user = userEvent.setup()
    const empty = {
      ...trackResources([
        {
          url: 'https://example.com/empty',
          title: 'Empty',
          kind: 'article' as const,
          reason: 'r',
        },
      ])[0]!,
      fetchStatus: 'read' as const,
      markdown: '',
    }
    const whitespace = {
      ...trackResources([
        {
          url: 'https://example.com/ws',
          title: 'Whitespace',
          kind: 'article' as const,
          reason: 'r',
        },
      ])[0]!,
      fetchStatus: 'read' as const,
      markdown: '   \n\t  ',
    }
    mockState({
      phase: 'done',
      topic: 'empty md',
      steps: [],
      resources: [empty, whitespace],
      answer: summary,
    })
    render(createElement(App))

    await user.click(screen.getAllByText('Empty')[0]!.closest('button') ?? screen.getAllByText('Empty')[0]!)
    expect(screen.getByText(t.sourceEmptyMarkdown)).toBeTruthy()
    expect(screen.queryByText(t.sourceReading)).toBeNull()
    expect((screen.getByRole('button', { name: t.copyMarkdown }) as HTMLButtonElement).disabled).toBe(
      true,
    )

    await user.click(
      screen.getAllByText('Whitespace')[0]!.closest('button') ?? screen.getAllByText('Whitespace')[0]!,
    )
    expect(screen.getByText(t.sourceEmptyMarkdown)).toBeTruthy()
    expect(screen.queryByText(t.sourceReading)).toBeNull()
    expect((screen.getByRole('button', { name: t.copyMarkdown }) as HTMLButtonElement).disabled).toBe(
      true,
    )
  })

  it('resets Copied on source switch and ignores a rejected clipboard write', async () => {
    const user = userEvent.setup()
    const resources = resourcesForViewer()
    mockState({
      phase: 'done',
      topic: 'copy reset',
      steps: [],
      resources,
      answer: summary,
    })
    const writeText = vi.fn().mockResolvedValue(undefined)
    vi.stubGlobal('navigator', {
      ...navigator,
      clipboard: { writeText },
    })
    render(createElement(App))

    await user.click(screen.getByRole('button', { name: t.citationLabel(1) }))
    await user.click(screen.getByRole('button', { name: t.copyMarkdown }))
    expect(writeText).toHaveBeenCalled()
    expect(screen.getByText(t.copied)).toBeTruthy()

    await user.click(screen.getAllByText('Second')[0]!.closest('button') ?? screen.getAllByText('Second')[0]!)
    expect(screen.queryByText(t.copied)).toBeNull()
    expect((screen.getByRole('button', { name: t.copyMarkdown }) as HTMLButtonElement).disabled).toBe(
      true,
    )

    writeText.mockRejectedValueOnce(new Error('denied'))
    await user.click(screen.getAllByText('Docs')[0]!.closest('button') ?? screen.getAllByText('Docs')[0]!)
    await user.click(screen.getByRole('button', { name: t.copyMarkdown }))
    expect(writeText).toHaveBeenCalledTimes(2)
    expect(screen.queryByText(t.copied)).toBeNull()
    expect(screen.getByRole('button', { name: t.copyMarkdown })).toBeTruthy()
    vi.unstubAllGlobals()
  })

  it('omits Open original when the resource URL is unsafe', async () => {
    const user = userEvent.setup()
    const unsafe = {
      ...trackResources([
        {
          url: 'javascript:alert(1)',
          title: 'Unsafe',
          kind: 'article' as const,
          reason: 'r',
        },
      ])[0]!,
      fetchStatus: 'read' as const,
      markdown: '# Hi',
    }
    mockState({
      phase: 'done',
      topic: 'unsafe url',
      steps: [],
      resources: [unsafe],
      answer: summary,
    })
    render(createElement(App))
    await user.click(screen.getAllByText('Unsafe')[0]!.closest('button') ?? screen.getAllByText('Unsafe')[0]!)
    expect(screen.getByRole('heading', { level: 3, name: 'Hi' })).toBeTruthy()
    expect(screen.queryByRole('link', { name: new RegExp(t.openOriginal) })).toBeNull()
    const viewer = screen.getByRole('heading', { level: 2, name: 'Unsafe' }).closest('article')
    expect(viewer?.querySelector(`a[href]`)).toBeNull()
  })

  it('resets the center pane scroll when opening or switching sources', async () => {
    const user = userEvent.setup()
    const resources = resourcesForViewer()
    mockState({
      phase: 'done',
      topic: 'scroll reset',
      steps: [],
      resources,
      answer: summary,
    })
    render(createElement(App))
    const pane = document.querySelector('main .overflow-y-auto') as HTMLDivElement | null
    expect(pane).not.toBeNull()
    Object.defineProperty(pane!, 'scrollTop', { value: 240, writable: true, configurable: true })
    expect(pane!.scrollTop).toBe(240)

    await user.click(screen.getByRole('button', { name: t.citationLabel(1) }))
    expect(pane!.scrollTop).toBe(0)

    Object.defineProperty(pane!, 'scrollTop', { value: 180, writable: true, configurable: true })
    await user.click(screen.getAllByText('Second')[0]!.closest('button') ?? screen.getAllByText('Second')[0]!)
    expect(pane!.scrollTop).toBe(0)
  })

  it('exposes Open original with a spaced accessible name and decorative arrows', async () => {
    const user = userEvent.setup()
    mockState({
      phase: 'done',
      topic: 'open original a11y',
      steps: [],
      resources: resourcesForViewer(),
      answer: summary,
    })
    render(createElement(App))
    await user.click(screen.getByRole('button', { name: t.citationLabel(1) }))

    const open = screen.getByRole('link', { name: `${t.openOriginal} ${t.opensInNewTab}` })
    expect(open.getAttribute('href')).toBe('https://example.com/docs')
    const arrow = open.querySelector('[aria-hidden="true"]')
    expect(arrow?.textContent).toBe('↗')

    const back = screen.getByRole('button', { name: t.backToSummary })
    expect(back.querySelector('[aria-hidden="true"]')?.textContent).toBe('←')
  })
})
