import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { t } from '@/i18n'
import type { Answer, ResearchState, Resource } from '@/lib/research'

const useResearchMock = vi.fn()

vi.mock('@/lib/research', async () => {
  const actual = await vi.importActual<typeof import('./lib/research')>('./lib/research')
  return {
    ...actual,
    useResearch: (...args: unknown[]) => useResearchMock(...args),
  }
})

import App, { GuideStepCard, Results, SOURCE_PREVIEW_COUNT, Steps, sourcesExpandedForCite } from './App'

afterEach(() => {
  cleanup()
})

const resource: Resource = {
  url: 'https://example.com/docs',
  title: 'Docs',
  kind: 'documentation',
  reason: 'Official docs',
}

function manyResources(count: number): Resource[] {
  return Array.from({ length: count }, (_, i) => ({
    url: `https://example.com/page-${i + 1}`,
    title:
      i === 2
        ? 'Long title with 非同期ランタイム detail that should clamp to two lines in the compact list'
        : `Source ${i + 1}`,
    kind: 'documentation' as const,
    reason: `Reason for source ${i + 1} should stay out of the compact row`,
  }))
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
    expect(html).toContain(`>${t.sourcesHeading(1)}</h2>`)
    expect(html).toContain('Learn basics')
    expect(html).toContain('Start here.')
    expect(html).toContain(`>${t.sourcesLabel}:</span>`)
    expect(html).toContain(`>${t.nextTopicsLabel}</p>`)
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
    // Steps related topics get no onSearchTopic while running, so they stay plain text.
    expect(html).toContain('Pinning in Rust')
    expect(html).not.toContain(`aria-label="${t.searchTopic('Pinning in Rust')}"`)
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

  it('collapses the finished progress log above a guide so the answer stays near the search box', () => {
    mockState({
      phase: 'done',
      topic: 'learn rust async',
      steps: finishedSteps,
      resources: [resource],
      answer: guide,
    })
    const html = renderApp()
    expect(html).toContain(`aria-expanded="false"`)
    expect(html).toContain(t.completedSteps(finishedSteps.length))
    expect(html).toContain(t.expandSteps)
    expect(html).toMatch(/<ol[^>]*\bhidden\b/)
    expect(html).toContain('Start here.')
    expect(html).toContain('Learn basics')
  })

  it('collapses the finished progress log above a short summary', () => {
    mockState({
      phase: 'done',
      topic: 'what is tokio',
      steps: finishedSteps,
      resources: [resource],
      answer: summary,
    })
    const html = renderApp()
    expect(html).toContain(`aria-expanded="false"`)
    expect(html).toContain(t.completedSteps(finishedSteps.length))
    expect(html).toMatch(/<ol[^>]*\bhidden\b/)
    expect(html).toContain('Tokio is an async runtime.')
  })

  it('keeps the full progress log open while the run is still going', () => {
    mockState({
      phase: 'running',
      topic: 'learn rust async',
      stage: 'writing',
      done: 0,
      total: 0,
      steps: finishedSteps,
    })
    const html = renderApp()
    expect(html).not.toContain('aria-expanded')
    expect(html).not.toContain(t.completedSteps(finishedSteps.length))
    expect(html).not.toMatch(/<ol[^>]*\bhidden\b/)
    expect(html).toContain('Found 3 related topics')
    expect(html).toContain('Searched “learn rust async”')
    expect(html).toContain('Read tokio.rs')
  })

  it('collapses steps on a links-only finish and still shows sources', () => {
    mockState({
      phase: 'done',
      topic: 'rust async',
      steps: finishedSteps,
      resources: [resource],
    })
    const html = renderApp()
    expect(html).toContain(`aria-expanded="false"`)
    expect(html).toContain(t.completedSteps(finishedSteps.length))
    expect(html).toMatch(/<ol[^>]*\bhidden\b/)
    expect(html).toContain(`>${t.sourcesHeading(1)}</h2>`)
    expect(html).toContain('Docs')
  })

  it('collapses steps after a late failure but keeps the error notice visible', () => {
    mockState({
      phase: 'error',
      topic: 'rust async',
      steps: finishedSteps,
      code: 'gateway_unreachable',
      resources: [resource],
    })
    const html = renderApp()
    expect(html).toContain(`aria-expanded="false"`)
    expect(html).toMatch(/<ol[^>]*\bhidden\b/)
    expect(html).toContain(t.somethingWentWrong)
    expect(html).toContain(t.errors.gateway_unreachable.title)
    expect(html).toContain('Docs')
  })

  it('shows a compact source list with badges and hides long descriptions', () => {
    const resources = manyResources(SOURCE_PREVIEW_COUNT + 2)
    mockState({
      phase: 'done',
      topic: 'what is tokio',
      steps: [],
      resources,
      answer: summary,
    })
    const html = renderApp()
    expect(html).toContain(`>${t.sourcesHeading(resources.length)}</h2>`)
    expect(html).toContain(t.showAllSources(resources.length))
    expect(html).toContain('Source 1')
    expect(html).toContain(`source-${SOURCE_PREVIEW_COUNT}`)
    expect(html).not.toContain(`source-${SOURCE_PREVIEW_COUNT + 1}`)
    expect(html).not.toContain('Reason for source')
    expect(html).toContain('title="Long title with 非同期ランタイム')
    expect(html).toContain('line-clamp-2')
    expect(html).toContain('example.com')
    expect(html).toContain(t.kinds.documentation)
  })
})

describe('Steps disclosure', () => {
  it('expands the finished log and exposes the open state to assistive tech', () => {
    const collapsed = renderToStaticMarkup(
      createElement(Steps, { steps: finishedSteps, compact: true, defaultExpanded: false }),
    )
    expect(collapsed).toContain(`aria-expanded="false"`)
    expect(collapsed).toContain(t.expandSteps)
    expect(collapsed).toMatch(/<ol[^>]*\bhidden\b/)
    expect(collapsed).toContain('aria-controls="research-steps"')
    expect(collapsed).toContain('id="research-steps"')

    const expanded = renderToStaticMarkup(
      createElement(Steps, { steps: finishedSteps, compact: true, defaultExpanded: true }),
    )
    expect(expanded).toContain(`aria-expanded="true"`)
    expect(expanded).toContain(t.collapseSteps)
    expect(expanded).not.toMatch(/<ol[^>]*\bhidden\b/)
    expect(expanded).toContain('Found 3 related topics')
    expect(expanded).toContain('Searched “learn rust async”')
    expect(expanded).toContain('Read tokio.rs')
  })
})

describe('Results disclosure', () => {
  it('expands and collapses the source list past the preview count', () => {
    const resources = manyResources(8)
    const collapsed = renderToStaticMarkup(
      createElement(Results, {
        resources,
        highlight: null,
        expanded: false,
        onExpandedChange: () => {},
      }),
    )
    expect(collapsed).toContain(t.showAllSources(8))
    expect(collapsed).toContain('id="source-5"')
    expect(collapsed).not.toContain('id="source-6"')
    expect(collapsed).toContain('aria-expanded="false"')
    expect(collapsed).toContain('aria-controls="source-list"')
    expect(collapsed).toContain('id="source-list"')
    expect(collapsed).toContain('border-t')

    const expanded = renderToStaticMarkup(
      createElement(Results, {
        resources,
        highlight: null,
        expanded: true,
        onExpandedChange: () => {},
      }),
    )
    expect(expanded).toContain(t.showFewerSources)
    expect(expanded).toContain('id="source-8"')
    expect(expanded).toContain('aria-expanded="true"')
    // Expanded rows stay visible immediately — no staggered fade-up on each row.
    expect(expanded).not.toMatch(/id="source-8"[^>]*fade-up/)
  })

  it('hides the show-all control when there are exactly five sources', () => {
    const resources = manyResources(SOURCE_PREVIEW_COUNT)
    const html = renderToStaticMarkup(
      createElement(Results, {
        resources,
        highlight: null,
        expanded: false,
        onExpandedChange: () => {},
      }),
    )
    expect(html).toContain('id="source-5"')
    expect(html).not.toContain(t.showAllSources(SOURCE_PREVIEW_COUNT))
    expect(html).not.toContain('aria-expanded')
  })

  it('knows which citation indexes need the compact list to open', () => {
    expect(sourcesExpandedForCite(5)).toBe(false)
    expect(sourcesExpandedForCite(6)).toBe(true)
    expect(sourcesExpandedForCite(8)).toBe(true)
  })
})

describe('citation click opens hidden sources', () => {
  beforeEach(() => {
    useResearchMock.mockReset()
    Element.prototype.scrollIntoView = vi.fn()
  })

  it('opens the list and shows source 8 when that citation pill is clicked', async () => {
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

    render(createElement(App))

    expect(document.getElementById('source-8')).toBeNull()
    expect(screen.getByRole('button', { name: t.showAllSources(8) })).toBeTruthy()

    await user.click(screen.getByRole('button', { name: t.citationLabel(8) }))

    expect(document.getElementById('source-8')).not.toBeNull()
    expect(screen.getByRole('button', { name: t.showFewerSources })).toBeTruthy()
    expect(screen.getByText('Source 8')).toBeTruthy()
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

  it('keeps the expanded source list when a run goes from running to done', async () => {
    const user = userEvent.setup()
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

    await user.click(screen.getByRole('button', { name: t.showAllSources(8) }))
    expect(document.getElementById('source-8')).not.toBeNull()
    expect(screen.getByRole('button', { name: t.showFewerSources })).toBeTruthy()

    useResearchMock.mockReturnValue({ state: doneState, start, reset: vi.fn() })
    rerender(createElement(App))

    // Progress must not remount when the run settles, or expand state is lost.
    expect(document.getElementById('source-8')).not.toBeNull()
    expect(screen.getByRole('button', { name: t.showFewerSources })).toBeTruthy()
  })

  it('collapses sources again after a repeated search for the same topic', async () => {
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

    await user.click(screen.getByRole('button', { name: t.showAllSources(8) }))
    expect(document.getElementById('source-8')).not.toBeNull()

    await user.type(screen.getByLabelText(t.topicLabel), 'what is tokio')
    await user.click(screen.getByRole('button', { name: t.search }))
    expect(start).toHaveBeenCalledWith('what is tokio')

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

    useResearchMock.mockReturnValue({ state: doneState, start, reset: vi.fn() })
    rerender(createElement(App))

    expect(document.getElementById('source-8')).toBeNull()
    expect(screen.getByRole('button', { name: t.showAllSources(8) })).toBeTruthy()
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
